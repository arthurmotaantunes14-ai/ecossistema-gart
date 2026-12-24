package app.gart.mobile

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

/** Modern slate-indigo design tokens shared across all Gart Android screens. */
object UiTheme {
    val bg = Color.rgb(244, 246, 251)          // #F4F6FB
    val surface = Color.WHITE                  // #FFFFFF
    val surfaceMuted = Color.rgb(238, 242, 255)// #EEF2FF
    val surfaceNeutral = Color.rgb(241, 245, 249) // #F1F5F9
    val border = Color.rgb(226, 232, 240)      // #E2E8F0
    val borderAccent = Color.rgb(199, 210, 254)// #C7D2FE

    val primary = Color.rgb(79, 70, 229)       // #4F46E5 Indigo
    val primaryDark = Color.rgb(67, 56, 202)   // #4338CA
    val accent = Color.rgb(124, 58, 237)       // #7C3AED Violet
    val sky = Color.rgb(2, 132, 199)           // #0284C7
    val success = Color.rgb(5, 150, 105)       // #059669
    val successBg = Color.rgb(236, 253, 245)   // #ECFDF5
    val warning = Color.rgb(180, 83, 9)        // #B45309
    val warningBg = Color.rgb(255, 251, 235)   // #FFFBEB
    val danger = Color.rgb(220, 38, 38)        // #DC2626
    val dangerBg = Color.rgb(254, 242, 242)    // #FEF2F2

    val textPrimary = Color.rgb(15, 23, 42)    // #0F172A
    val textSecondary = Color.rgb(71, 85, 105) // #475569
    val textMuted = Color.rgb(100, 116, 139)   // #64748B
    val textHint = Color.rgb(148, 163, 184)    // #94A3B8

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
