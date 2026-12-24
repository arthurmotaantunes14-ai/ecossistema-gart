package app.gart.mobile

import android.app.AlertDialog
import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

/**
 * Dynamic slate-indigo design tokens supporting automatic system dark/light detection
 * plus optional manual override ("auto" | "light" | "dark").
 */
object UiTheme {
    private const val PREFS = "gart_theme"
    private const val KEY_MODE = "mode"

    var isDark: Boolean = false
        private set

    var bg = Color.rgb(244, 246, 251)
    var surface = Color.WHITE
    var surfaceMuted = Color.rgb(238, 242, 255)
    var surfaceNeutral = Color.rgb(241, 245, 249)
    var border = Color.rgb(226, 232, 240)
    var borderAccent = Color.rgb(199, 210, 254)

    var primary = Color.rgb(79, 70, 229)
    var primaryDark = Color.rgb(67, 56, 202)
    var accent = Color.rgb(124, 58, 237)
    var sky = Color.rgb(2, 132, 199)
    var success = Color.rgb(5, 150, 105)
    var successBg = Color.rgb(236, 253, 245)
    var warning = Color.rgb(180, 83, 9)
    var warningBg = Color.rgb(255, 251, 235)
    var danger = Color.rgb(220, 38, 38)
    var dangerBg = Color.rgb(254, 242, 242)

    var textPrimary = Color.rgb(15, 23, 42)
    var textSecondary = Color.rgb(71, 85, 105)
    var textMuted = Color.rgb(100, 116, 139)
    var textHint = Color.rgb(148, 163, 184)

    fun savedMode(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_MODE, "auto") ?: "auto"

    fun setMode(ctx: Context, mode: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(KEY_MODE, mode).apply()
        apply(ctx)
    }

    fun isSystemDark(ctx: Context): Boolean {
        val mask = ctx.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
        return mask == Configuration.UI_MODE_NIGHT_YES
    }

    fun apply(ctx: Context) {
        isDark = when (savedMode(ctx)) {
            "dark" -> true
            "light" -> false
            else -> isSystemDark(ctx)
        }
        if (isDark) {
            bg = Color.rgb(15, 23, 42)              // #0F172A
            surface = Color.rgb(30, 41, 59)         // #1E293B
            surfaceMuted = Color.rgb(49, 46, 129)   // #312E81
            surfaceNeutral = Color.rgb(51, 65, 85)  // #334155
            border = Color.rgb(51, 65, 85)          // #334155
            borderAccent = Color.rgb(99, 102, 241)  // #6366F1

            primary = Color.rgb(99, 102, 241)       // #6366F1
            primaryDark = Color.rgb(79, 70, 229)    // #4F46E5
            accent = Color.rgb(139, 92, 246)        // #8B5CF6
            sky = Color.rgb(56, 189, 248)           // #38BDF8
            success = Color.rgb(52, 211, 153)       // #34D399
            successBg = Color.rgb(6, 78, 59)        // #064E3B
            warning = Color.rgb(251, 191, 36)       // #FBBF24
            warningBg = Color.rgb(69, 26, 3)        // #451A03
            danger = Color.rgb(248, 113, 113)       // #F87171
            dangerBg = Color.rgb(69, 10, 10)        // #450A0A

            textPrimary = Color.rgb(248, 250, 252)  // #F8FAFC
            textSecondary = Color.rgb(203, 213, 225)// #CBD5E1
            textMuted = Color.rgb(148, 163, 184)    // #94A3B8
            textHint = Color.rgb(100, 116, 139)     // #64748B
        } else {
            bg = Color.rgb(244, 246, 251)           // #F4F6FB
            surface = Color.WHITE                   // #FFFFFF
            surfaceMuted = Color.rgb(238, 242, 255) // #EEF2FF
            surfaceNeutral = Color.rgb(241, 245, 249)// #F1F5F9
            border = Color.rgb(226, 232, 240)       // #E2E8F0
            borderAccent = Color.rgb(199, 210, 254) // #C7D2FE

            primary = Color.rgb(79, 70, 229)        // #4F46E5
            primaryDark = Color.rgb(67, 56, 202)    // #4338CA
            accent = Color.rgb(124, 58, 237)        // #7C3AED
            sky = Color.rgb(2, 132, 199)            // #0284C7
            success = Color.rgb(5, 150, 105)        // #059669
            successBg = Color.rgb(236, 253, 245)    // #ECFDF5
            warning = Color.rgb(180, 83, 9)         // #B45309
            warningBg = Color.rgb(255, 251, 235)    // #FFFBEB
            danger = Color.rgb(220, 38, 38)         // #DC2626
            dangerBg = Color.rgb(254, 242, 242)     // #FEF2F2

            textPrimary = Color.rgb(15, 23, 42)     // #0F172A
            textSecondary = Color.rgb(71, 85, 105)  // #475569
            textMuted = Color.rgb(100, 116, 139)    // #64748B
            textHint = Color.rgb(148, 163, 184)     // #94A3B8
        }
    }

    fun dialogBuilder(ctx: Context): AlertDialog.Builder {
        val style = if (isDark) android.R.style.Theme_DeviceDefault_Dialog_Alert
        else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert
        return AlertDialog.Builder(ctx, style)
    }

    fun dp(ctx: Context, value: Int): Int = (value * ctx.resources.displayMetrics.density).toInt()

    fun rounded(ctx: Context, color: Int, radiusDp: Int, strokeColor: Int = Color.TRANSPARENT, strokeDp: Int = 0): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = dp(ctx, radiusDp).toFloat()
            if (strokeDp > 0 && strokeColor != Color.TRANSPARENT) {
                setStroke(dp(ctx, strokeDp).coerceAtLeast(1), strokeColor)
            }
        }

    fun gradient(ctx: Context, startColor: Int, endColor: Int, radiusDp: Int): GradientDrawable =
        GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(startColor, endColor)).apply {
            cornerRadius = dp(ctx, radiusDp).toFloat()
        }

    fun bubbleShape(ctx: Context, color: Int, isUser: Boolean, strokeColor: Int = Color.TRANSPARENT): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            val big = dp(ctx, 18).toFloat()
            val small = dp(ctx, 5).toFloat()
            cornerRadii = if (isUser) {
                floatArrayOf(big, big, big, big, small, small, big, big)
            } else {
                floatArrayOf(big, big, big, big, big, big, small, small)
            }
            if (strokeColor != Color.TRANSPARENT) {
                setStroke(dp(ctx, 1).coerceAtLeast(1), strokeColor)
            }
        }

    fun label(ctx: Context, text: String, sizeSp: Float, color: Int, bold: Boolean = false): TextView =
        TextView(ctx).apply {
            this.text = text
            textSize = sizeSp
            setTextColor(color)
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    fun badge(ctx: Context, text: String, bgColor: Int, fgColor: Int): TextView =
        TextView(ctx).apply {
            this.text = text
            textSize = 11f
            setTextColor(fgColor)
            setTypeface(typeface, Typeface.BOLD)
            background = rounded(ctx, bgColor, 8)
            setPadding(dp(ctx, 8), dp(ctx, 3), dp(ctx, 8), dp(ctx, 3))
            gravity = Gravity.CENTER
        }

    fun button(
        ctx: Context,
        text: String,
        bgColor: Int = surfaceNeutral,
        fgColor: Int = textPrimary,
        radiusDp: Int = 12,
        strokeColor: Int = border,
        action: () -> Unit
    ): Button = Button(ctx).apply {
        this.text = text
        textSize = 13f
        isAllCaps = false
        setTextColor(fgColor)
        setTypeface(typeface, Typeface.BOLD)
        background = rounded(ctx, bgColor, radiusDp, strokeColor, if (strokeColor != Color.TRANSPARENT) 1 else 0)
        setPadding(dp(ctx, 12), dp(ctx, 6), dp(ctx, 12), dp(ctx, 6))
        minHeight = 0
        minimumHeight = 0
        minWidth = 0
        minimumWidth = 0
        stateListAnimator = null
        setOnClickListener { action() }
    }

    fun primaryButton(ctx: Context, text: String, radiusDp: Int = 14, action: () -> Unit): Button =
        button(ctx, text, primary, Color.WHITE, radiusDp, Color.TRANSPARENT, action)

    fun inputField(ctx: Context, hintText: String, singleLine: Boolean = true): EditText =
        EditText(ctx).apply {
            hint = hintText
            setSingleLine(singleLine)
            setTextColor(textPrimary)
            setHintTextColor(textHint)
            textSize = 14f
            background = rounded(ctx, surface, 14, border, 1)
            setPadding(dp(ctx, 14), dp(ctx, 11), dp(ctx, 14), dp(ctx, 11))
        }
}
