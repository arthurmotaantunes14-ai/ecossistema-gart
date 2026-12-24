package app.gart.mobile

import android.app.Activity
import android.content.Context
import android.os.Build
import android.os.CancellationSignal
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CredentialManager
import androidx.credentials.CredentialManagerCallback
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.GetCredentialResponse
import androidx.credentials.exceptions.ClearCredentialException
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseAuthUserCollisionException
import com.google.firebase.auth.FirebaseUser
import com.google.firebase.auth.GoogleAuthProvider
import com.google.firebase.auth.OAuthProvider
import java.util.concurrent.Executor

/**
 * Handles Google Account selection (OAuth) via Android Credential Manager and Firebase Auth,
 * supporting both direct sign-in, switching accounts, and linking Google to an existing
 * Firebase account. Falls back to Firebase's web OAuth flow (prompt=select_account) when
 * Credential Manager or a Web Client ID is unavailable.
 */
object GoogleFirebaseAuth {
    private const val PREF_WEB_CLIENT_ID = "google_web_client_id"

    fun resolveWebClientId(context: Context): String {
        val custom = SecureStore.read(context, PREF_WEB_CLIENT_ID).orEmpty().trim()
        if (custom.isNotBlank()) return custom
        val resId = context.resources.getIdentifier("default_web_client_id", "string", context.packageName)
        return if (resId != 0) context.getString(resId).trim() else ""
    }

    fun saveCustomWebClientId(context: Context, clientId: String) {
        val clean = clientId.trim()
        if (clean.isBlank()) SecureStore.remove(context, PREF_WEB_CLIENT_ID)
        else SecureStore.write(context, PREF_WEB_CLIENT_ID, clean)
    }

    fun hasGoogleLinked(user: FirebaseUser?): Boolean {
        if (user == null) return false
        return user.providerData.any { it.providerId == GoogleAuthProvider.PROVIDER_ID }
    }

    fun providerNames(user: FirebaseUser?): List<String> {
        if (user == null) return emptyList()
        return user.providerData
            .map { it.providerId }
            .filter { it != "firebase" }
            .distinct()
            .map {
                when (it) {
                    "google.com" -> "Google"
                    "password" -> "E-mail/Senha"
                    else -> it
                }
            }
    }

    fun googleEmail(user: FirebaseUser?): String {
        val info = user?.providerData?.firstOrNull { it.providerId == GoogleAuthProvider.PROVIDER_ID }
        return info?.email?.takeIf { it.isNotBlank() } ?: user?.email.orEmpty()
    }

    /**
     * Opens the Google Account Picker and either signs in to Firebase or links the chosen
     * Google account to [FirebaseAuth.getInstance().currentUser].
     */
    fun launchGoogleAccountPicker(
        activity: Activity,
        linkToCurrentUser: Boolean,
        onSuccess: (FirebaseUser, Boolean) -> Unit,
        onError: (String) -> Unit
    ) {
        if (!CloudSync.isConfigured(activity)) {
            onError("O arquivo app/google-services.json ainda não foi adicionado ao projeto Android.")
            return
        }
        val webClientId = resolveWebClientId(activity)
        if (webClientId.isNotBlank()) {
            launchCredentialManager(activity, webClientId, linkToCurrentUser, onSuccess, onError)
        } else {
            launchFirebaseWebOAuth(activity, linkToCurrentUser, onSuccess, onError)
        }
    }

    /** Clears remembered credential state and opens the account picker to switch accounts. */
    fun switchGoogleAccount(
        activity: Activity,
        onSuccess: (FirebaseUser, Boolean) -> Unit,
        onError: (String) -> Unit
    ) {
        val manager = CredentialManager.create(activity)
        val executor = mainExecutor(activity)
        manager.clearCredentialStateAsync(
            ClearCredentialStateRequest(),
            CancellationSignal(),
            executor,
            object : CredentialManagerCallback<Void?, ClearCredentialException> {
                override fun onResult(result: Void?) {
                    CloudSync.stop()
                    FirebaseAuth.getInstance().signOut()
                    launchGoogleAccountPicker(activity, false, onSuccess, onError)
                }

                override fun onError(e: ClearCredentialException) {
                    CloudSync.stop()
                    FirebaseAuth.getInstance().signOut()
                    launchGoogleAccountPicker(activity, false, onSuccess, onError)
                }
            }
        )
    }

    private fun launchCredentialManager(
        activity: Activity,
        webClientId: String,
        linkToCurrentUser: Boolean,
        onSuccess: (FirebaseUser, Boolean) -> Unit,
        onError: (String) -> Unit
    ) {
        val option = GetSignInWithGoogleOption.Builder(webClientId).build()
        val request = GetCredentialRequest.Builder()
            .addCredentialOption(option)
            .build()
        val manager = CredentialManager.create(activity)
        manager.getCredentialAsync(
            activity,
            request,
            CancellationSignal(),
            mainExecutor(activity),
            object : CredentialManagerCallback<GetCredentialResponse, GetCredentialException> {
                override fun onResult(result: GetCredentialResponse) {
                    val credential = result.credential
                    if (credential is CustomCredential &&
                        credential.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL
                    ) {
                        try {
                            val googleCred = GoogleIdTokenCredential.createFrom(credential.data)
                            val firebaseCred = GoogleAuthProvider.getCredential(googleCred.idToken, null)
                            completeFirebaseCredential(firebaseCred, linkToCurrentUser, onSuccess, onError)
                        } catch (e: Exception) {
                            onError("Não foi possível validar o token Google: ${e.localizedMessage ?: "tente novamente."}")
                        }
                    } else {
                        onError("O provedor retornou um tipo de credencial inesperado.")
                    }
                }

                override fun onError(e: GetCredentialException) {
                    when (e) {
                        is GetCredentialCancellationException -> onError("Seleção de conta cancelada.")
                        is NoCredentialException -> launchFirebaseWebOAuth(activity, linkToCurrentUser, onSuccess, onError)
                        else -> {
                            // Fallback to Firebase web OAuth when Play Services/SHA-1 isn't configured yet
                            launchFirebaseWebOAuth(activity, linkToCurrentUser, onSuccess, onError)
                        }
                    }
                }
            }
        )
    }

    /**
     * Web OAuth flow via Firebase Auth with prompt=select_account so the user can choose
     * any Google account (even one not configured on the Android device).
     */
    fun launchFirebaseWebOAuth(
        activity: Activity,
        linkToCurrentUser: Boolean,
        onSuccess: (FirebaseUser, Boolean) -> Unit,
        onError: (String) -> Unit
    ) {
        val auth = FirebaseAuth.getInstance()
        val provider = OAuthProvider.newBuilder("google.com")
            .addCustomParameter("prompt", "select_account")
            .build()

        val task = if (linkToCurrentUser && auth.currentUser != null) {
            auth.currentUser!!.startActivityForLinkWithProvider(activity, provider)
        } else {
            auth.startActivityForSignInWithProvider(activity, provider)
        }

        task.addOnSuccessListener { result ->
            val user = result.user ?: auth.currentUser
            if (user != null) onSuccess(user, linkToCurrentUser)
            else onError("Login Google concluído, mas o usuário Firebase não foi retornado.")
        }.addOnFailureListener { error ->
            onError(explainFirebaseAuthError(error, linkToCurrentUser))
        }
    }

    private fun completeFirebaseCredential(
        firebaseCred: com.google.firebase.auth.AuthCredential,
        linkToCurrentUser: Boolean,
        onSuccess: (FirebaseUser, Boolean) -> Unit,
        onError: (String) -> Unit
    ) {
        val auth = FirebaseAuth.getInstance()
        val current = auth.currentUser
        val task = if (linkToCurrentUser && current != null) {
            current.linkWithCredential(firebaseCred)
        } else {
            auth.signInWithCredential(firebaseCred)
        }
        task.addOnSuccessListener { result ->
            val user = result.user ?: auth.currentUser
            if (user != null) onSuccess(user, linkToCurrentUser)
            else onError("Autenticação concluída sem usuário retornado.")
        }.addOnFailureListener { error ->
            onError(explainFirebaseAuthError(error, linkToCurrentUser))
        }
    }

    fun unlinkGoogle(
        onSuccess: (FirebaseUser) -> Unit,
        onError: (String) -> Unit
    ) {
        val user = FirebaseAuth.getInstance().currentUser
        if (user == null) {
            onError("Nenhuma conta conectada.")
            return
        }
        val providers = providerNames(user)
        if (providers.size <= 1) {
            onError("Adicione e-mail/senha antes de desvincular o único método de acesso.")
            return
        }
        user.unlink(GoogleAuthProvider.PROVIDER_ID)
            .addOnSuccessListener { result ->
                onSuccess(result.user ?: user)
            }
            .addOnFailureListener { error ->
                onError("Não foi possível desvincular: ${error.localizedMessage ?: "erro desconhecido"}")
            }
    }

    private fun explainFirebaseAuthError(error: Exception, linking: Boolean): String {
        return when {
            error is FirebaseAuthUserCollisionException ->
                "Essa conta Google já está ligada a outra conta Firebase. Saia da conta atual e entre diretamente com essa conta Google."
            error.localizedMessage?.contains("OPERATION_NOT_ALLOWED", true) == true ->
                "O login com Google ainda não está ativado no Firebase Console (Authentication → Sign-in method → Google)."
            error.localizedMessage?.contains("DEVELOPER_ERROR", true) == true ->
                "Verifique se o SHA-1 do APK e o Web Client ID estão cadastrados no projeto Firebase."
            else ->
                if (linking) "Não consegui vincular a conta Google: ${error.localizedMessage ?: "tente novamente."}"
                else "Não consegui entrar com Google: ${error.localizedMessage ?: "tente novamente."}"
        }
    }

    private fun mainExecutor(activity: Activity): Executor =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) activity.mainExecutor
        else Executor { command -> activity.runOnUiThread(command) }
}
