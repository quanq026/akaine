.class Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;
.super Ljava/lang/Object;
.source "AkaineLinkPlayChat73.java"

# interfaces
.implements Ljava/lang/Runnable;


# annotations
.annotation system Ldalvik/annotation/EnclosingMethod;
    value = Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->openInputDialog()V
.end annotation

.annotation system Ldalvik/annotation/InnerClass;
    accessFlags = 0x0
    name = null
.end annotation


# instance fields
.field final synthetic val$act:Landroid/app/Activity;


# direct methods
.method constructor <init>(Landroid/app/Activity;)V
    .registers 2
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "()V"
        }
    .end annotation

    .line 177
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public run()V
    .registers 17

    .line 180
    move-object/from16 v1, p0

    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$100()Z

    move-result v0

    if-nez v0, :cond_2a7

    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$200()Z

    move-result v0

    if-eqz v0, :cond_2a7

    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$300()J

    move-result-wide v2

    const-wide/16 v4, 0x0

    cmp-long v0, v2, v4

    if-lez v0, :cond_2a7

    iget-object v0, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z

    move-result v0

    if-eqz v0, :cond_22

    goto/16 :goto_2a7

    .line 183
    :cond_22
    const/4 v0, 0x1

    invoke-static {v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$102(Z)Z

    .line 185
    :try_start_26
    iget-object v3, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-virtual {v3}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;

    move-result-object v3

    invoke-virtual {v3}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;

    move-result-object v3

    iget v3, v3, Landroid/util/DisplayMetrics;->density:F

    .line 186
    iget-object v4, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-virtual {v4}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;

    move-result-object v4

    invoke-virtual {v4}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;

    move-result-object v4

    iget v4, v4, Landroid/util/DisplayMetrics;->widthPixels:I

    .line 187
    const/high16 v5, 0x40c00000    # 6.0f

    mul-float/2addr v5, v3

    invoke-static {v5}, Ljava/lang/Math;->round(F)I

    move-result v5

    .line 188
    const/high16 v6, 0x41000000    # 8.0f

    mul-float/2addr v6, v3

    invoke-static {v6}, Ljava/lang/Math;->round(F)I

    move-result v6

    .line 189
    const/high16 v7, 0x41200000    # 10.0f

    mul-float/2addr v7, v3

    invoke-static {v7}, Ljava/lang/Math;->round(F)I

    move-result v7

    .line 190
    const/high16 v8, 0x41400000    # 12.0f

    mul-float/2addr v8, v3

    invoke-static {v8}, Ljava/lang/Math;->round(F)I

    move-result v8

    .line 191
    const/high16 v9, 0x41600000    # 14.0f

    mul-float v10, v3, v9

    invoke-static {v10}, Ljava/lang/Math;->round(F)I

    move-result v10

    .line 192
    const/high16 v11, 0x41900000    # 18.0f

    mul-float/2addr v11, v3

    invoke-static {v11}, Ljava/lang/Math;->round(F)I

    move-result v11

    .line 193
    const/high16 v12, 0x41a00000    # 20.0f

    mul-float/2addr v12, v3

    invoke-static {v12}, Ljava/lang/Math;->round(F)I

    move-result v12

    .line 194
    const/high16 v13, 0x3f800000    # 1.0f

    mul-float/2addr v13, v3

    invoke-static {v13}, Ljava/lang/Math;->round(F)I

    move-result v13

    invoke-static {v0, v13}, Ljava/lang/Math;->max(II)I

    move-result v13

    .line 195
    const/high16 v14, 0x3fc00000    # 1.5f

    mul-float/2addr v14, v3

    invoke-static {v14}, Ljava/lang/Math;->round(F)I

    move-result v14

    const/4 v15, 0x2

    invoke-static {v15, v14}, Ljava/lang/Math;->max(II)I

    move-result v14

    .line 197
    new-instance v9, Landroid/graphics/drawable/GradientDrawable;

    invoke-direct {v9}, Landroid/graphics/drawable/GradientDrawable;-><init>()V

    .line 198
    const v2, -0xde1e7d5

    invoke-virtual {v9, v2}, Landroid/graphics/drawable/GradientDrawable;->setColor(I)V

    .line 199
    int-to-float v2, v7

    invoke-virtual {v9, v2}, Landroid/graphics/drawable/GradientDrawable;->setCornerRadius(F)V

    .line 200
    const v2, -0x576934

    invoke-virtual {v9, v14, v2}, Landroid/graphics/drawable/GradientDrawable;->setStroke(II)V

    .line 202
    new-instance v2, Landroid/widget/LinearLayout;

    iget-object v14, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v2, v14}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V

    .line 203
    invoke-virtual {v2, v0}, Landroid/widget/LinearLayout;->setOrientation(I)V

    .line 204
    invoke-virtual {v2, v9}, Landroid/widget/LinearLayout;->setBackground(Landroid/graphics/drawable/Drawable;)V

    .line 205
    invoke-virtual {v2, v11, v10, v11, v10}, Landroid/widget/LinearLayout;->setPadding(IIII)V

    .line 207
    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$400()Ljava/lang/String;

    move-result-object v9

    .line 208
    if-eqz v9, :cond_d2

    invoke-virtual {v9}, Ljava/lang/String;->length()I

    move-result v11

    if-lez v11, :cond_d2

    .line 209
    new-instance v11, Ljava/lang/StringBuilder;

    invoke-direct {v11}, Ljava/lang/StringBuilder;-><init>()V

    const-string v14, "LINK PLAY CHAT  ["

    invoke-virtual {v11, v14}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v11

    invoke-virtual {v11, v9}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v9

    const-string v11, "]"

    invoke-virtual {v9, v11}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v9

    invoke-virtual {v9}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v9

    goto :goto_d4

    .line 210
    :cond_d2
    const-string v9, "LINK PLAY CHAT"

    .line 212
    :goto_d4
    new-instance v11, Landroid/widget/TextView;

    iget-object v14, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v11, v14}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V

    .line 213
    invoke-virtual {v11, v9}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    .line 214
    const v9, -0x1d2d01

    invoke-virtual {v11, v9}, Landroid/widget/TextView;->setTextColor(I)V

    .line 215
    const/high16 v9, 0x41700000    # 15.0f

    invoke-virtual {v11, v15, v9}, Landroid/widget/TextView;->setTextSize(IF)V

    .line 216
    sget-object v14, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;

    invoke-virtual {v11, v14}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V

    .line 217
    const v14, 0x3d75c28f    # 0.06f

    invoke-virtual {v11, v14}, Landroid/widget/TextView;->setLetterSpacing(F)V

    .line 218
    new-instance v14, Landroid/widget/LinearLayout$LayoutParams;

    const/4 v9, -0x1

    const/4 v15, -0x2

    invoke-direct {v14, v9, v15}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V

    .line 221
    iput v7, v14, Landroid/widget/LinearLayout$LayoutParams;->bottomMargin:I

    .line 222
    invoke-virtual {v2, v11, v14}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 224
    new-instance v11, Landroid/graphics/drawable/GradientDrawable;

    invoke-direct {v11}, Landroid/graphics/drawable/GradientDrawable;-><init>()V

    .line 225
    const v14, -0xedf1e4

    invoke-virtual {v11, v14}, Landroid/graphics/drawable/GradientDrawable;->setColor(I)V

    .line 226
    int-to-float v5, v5

    invoke-virtual {v11, v5}, Landroid/graphics/drawable/GradientDrawable;->setCornerRadius(F)V

    .line 227
    const v14, -0x91a36c

    invoke-virtual {v11, v13, v14}, Landroid/graphics/drawable/GradientDrawable;->setStroke(II)V

    .line 229
    new-instance v14, Landroid/widget/EditText;

    iget-object v9, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v14, v9}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V

    .line 230
    invoke-virtual {v14, v0}, Landroid/widget/EditText;->setSingleLine(Z)V

    .line 231
    const/16 v9, 0x4001

    invoke-virtual {v14, v9}, Landroid/widget/EditText;->setInputType(I)V

    .line 232
    const v9, 0x10000004

    invoke-virtual {v14, v9}, Landroid/widget/EditText;->setImeOptions(I)V

    .line 233
    new-array v9, v0, [Landroid/text/InputFilter;

    new-instance v0, Landroid/text/InputFilter$LengthFilter;

    const/16 v15, 0x50

    invoke-direct {v0, v15}, Landroid/text/InputFilter$LengthFilter;-><init>(I)V

    const/4 v15, 0x0

    aput-object v0, v9, v15

    invoke-virtual {v14, v9}, Landroid/widget/EditText;->setFilters([Landroid/text/InputFilter;)V

    .line 234
    const-string v0, "Type message (max 80 chars)..."

    invoke-virtual {v14, v0}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V

    .line 235
    const v0, -0x80b01

    invoke-virtual {v14, v0}, Landroid/widget/EditText;->setTextColor(I)V

    .line 236
    const v0, -0x6a794b

    invoke-virtual {v14, v0}, Landroid/widget/EditText;->setHintTextColor(I)V

    .line 237
    const/high16 v0, 0x41700000    # 15.0f

    const/4 v9, 0x2

    invoke-virtual {v14, v9, v0}, Landroid/widget/EditText;->setTextSize(IF)V

    .line 238
    invoke-virtual {v14, v11}, Landroid/widget/EditText;->setBackground(Landroid/graphics/drawable/Drawable;)V

    .line 239
    invoke-virtual {v14, v8, v7, v8, v7}, Landroid/widget/EditText;->setPadding(IIII)V

    .line 240
    new-instance v0, Landroid/widget/LinearLayout$LayoutParams;

    const/4 v8, -0x1

    const/4 v9, -0x2

    invoke-direct {v0, v8, v9}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V

    invoke-virtual {v2, v14, v0}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 244
    new-instance v0, Landroid/widget/LinearLayout;

    iget-object v8, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v0, v8}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V

    .line 245
    const/4 v8, 0x0

    invoke-virtual {v0, v8}, Landroid/widget/LinearLayout;->setOrientation(I)V

    .line 246
    const v8, 0x800005

    invoke-virtual {v0, v8}, Landroid/widget/LinearLayout;->setGravity(I)V

    .line 247
    new-instance v8, Landroid/widget/LinearLayout$LayoutParams;

    const/4 v9, -0x1

    const/4 v11, -0x2

    invoke-direct {v8, v9, v11}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V

    .line 250
    iput v10, v8, Landroid/widget/LinearLayout$LayoutParams;->topMargin:I

    .line 251
    invoke-virtual {v2, v0, v8}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 253
    new-instance v8, Landroid/graphics/drawable/GradientDrawable;

    invoke-direct {v8}, Landroid/graphics/drawable/GradientDrawable;-><init>()V

    .line 254
    const v9, -0xd4dcc3

    invoke-virtual {v8, v9}, Landroid/graphics/drawable/GradientDrawable;->setColor(I)V

    .line 255
    invoke-virtual {v8, v5}, Landroid/graphics/drawable/GradientDrawable;->setCornerRadius(F)V

    .line 256
    const v9, -0x95a476

    invoke-virtual {v8, v13, v9}, Landroid/graphics/drawable/GradientDrawable;->setStroke(II)V

    .line 258
    new-instance v9, Landroid/widget/TextView;

    iget-object v10, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v9, v10}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V

    .line 259
    const-string v10, "Cancel"

    invoke-virtual {v9, v10}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    .line 260
    const v10, -0x2b3714

    invoke-virtual {v9, v10}, Landroid/widget/TextView;->setTextColor(I)V

    .line 261
    const/high16 v10, 0x41600000    # 14.0f

    const/4 v11, 0x2

    invoke-virtual {v9, v11, v10}, Landroid/widget/TextView;->setTextSize(IF)V

    .line 262
    const/16 v10, 0x11

    invoke-virtual {v9, v10}, Landroid/widget/TextView;->setGravity(I)V

    .line 263
    invoke-virtual {v9, v8}, Landroid/widget/TextView;->setBackground(Landroid/graphics/drawable/Drawable;)V

    .line 264
    invoke-virtual {v9, v12, v6, v12, v6}, Landroid/widget/TextView;->setPadding(IIII)V

    .line 265
    const/4 v8, 0x1

    invoke-virtual {v9, v8}, Landroid/widget/TextView;->setClickable(Z)V

    .line 266
    new-instance v8, Landroid/widget/LinearLayout$LayoutParams;

    const/4 v11, -0x2

    invoke-direct {v8, v11, v11}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V

    invoke-virtual {v0, v9, v8}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 270
    new-instance v8, Landroid/graphics/drawable/GradientDrawable;

    invoke-direct {v8}, Landroid/graphics/drawable/GradientDrawable;-><init>()V

    .line 271
    const v11, -0xa2bc74

    invoke-virtual {v8, v11}, Landroid/graphics/drawable/GradientDrawable;->setColor(I)V

    .line 272
    invoke-virtual {v8, v5}, Landroid/graphics/drawable/GradientDrawable;->setCornerRadius(F)V

    .line 273
    const v5, -0x394d10

    invoke-virtual {v8, v13, v5}, Landroid/graphics/drawable/GradientDrawable;->setStroke(II)V

    .line 275
    new-instance v5, Landroid/widget/TextView;

    iget-object v11, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v5, v11}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V

    .line 276
    const-string v11, "Send"

    invoke-virtual {v5, v11}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    .line 277
    const/4 v11, -0x1

    invoke-virtual {v5, v11}, Landroid/widget/TextView;->setTextColor(I)V

    .line 278
    const/high16 v11, 0x41600000    # 14.0f

    const/4 v13, 0x2

    invoke-virtual {v5, v13, v11}, Landroid/widget/TextView;->setTextSize(IF)V

    .line 279
    sget-object v11, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;

    invoke-virtual {v5, v11}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V

    .line 280
    invoke-virtual {v5, v10}, Landroid/widget/TextView;->setGravity(I)V

    .line 281
    invoke-virtual {v5, v8}, Landroid/widget/TextView;->setBackground(Landroid/graphics/drawable/Drawable;)V

    .line 282
    invoke-virtual {v5, v12, v6, v12, v6}, Landroid/widget/TextView;->setPadding(IIII)V

    .line 283
    const/4 v6, 0x1

    invoke-virtual {v5, v6}, Landroid/widget/TextView;->setClickable(Z)V

    .line 284
    new-instance v6, Landroid/widget/LinearLayout$LayoutParams;

    const/4 v8, -0x2

    invoke-direct {v6, v8, v8}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V

    .line 287
    iput v7, v6, Landroid/widget/LinearLayout$LayoutParams;->leftMargin:I

    .line 288
    invoke-virtual {v0, v5, v6}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 290
    new-instance v0, Landroid/app/AlertDialog$Builder;

    iget-object v6, v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    const v7, 0x10302d1

    invoke-direct {v0, v6, v7}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;I)V

    .line 292
    invoke-virtual {v0, v2}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;

    .line 294
    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->create()Landroid/app/AlertDialog;

    move-result-object v0

    .line 295
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;

    invoke-direct {v2, v1, v14, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;Landroid/app/AlertDialog;)V

    invoke-virtual {v9, v2}, Landroid/widget/TextView;->setOnClickListener(Landroid/view/View$OnClickListener;)V

    .line 302
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;

    invoke-direct {v2, v1, v14, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;Landroid/app/AlertDialog;)V

    invoke-virtual {v5, v2}, Landroid/widget/TextView;->setOnClickListener(Landroid/view/View$OnClickListener;)V

    .line 311
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;

    invoke-direct {v2, v1, v14, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;Landroid/app/AlertDialog;)V

    invoke-virtual {v14, v2}, Landroid/widget/EditText;->setOnEditorActionListener(Landroid/widget/TextView$OnEditorActionListener;)V

    .line 329
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$4;

    invoke-direct {v2, v1, v14}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$4;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    invoke-virtual {v0, v2}, Landroid/app/AlertDialog;->setOnDismissListener(Landroid/content/DialogInterface$OnDismissListener;)V

    .line 336
    invoke-virtual {v0}, Landroid/app/AlertDialog;->show()V

    .line 337
    invoke-virtual {v0}, Landroid/app/AlertDialog;->getWindow()Landroid/view/Window;

    move-result-object v0

    .line 338
    if-eqz v0, :cond_277

    .line 339
    new-instance v2, Landroid/graphics/drawable/ColorDrawable;

    const/4 v5, 0x0

    invoke-direct {v2, v5}, Landroid/graphics/drawable/ColorDrawable;-><init>(I)V

    invoke-virtual {v0, v2}, Landroid/view/Window;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    .line 340
    const/high16 v2, 0x43e60000    # 460.0f

    mul-float/2addr v2, v3

    invoke-static {v2}, Ljava/lang/Math;->round(F)I

    move-result v2

    const/high16 v5, 0x438c0000    # 280.0f

    mul-float/2addr v5, v3

    invoke-static {v5}, Ljava/lang/Math;->round(F)I

    move-result v5

    const/high16 v6, 0x42100000    # 36.0f

    mul-float/2addr v3, v6

    invoke-static {v3}, Ljava/lang/Math;->round(F)I

    move-result v3

    sub-int/2addr v4, v3

    invoke-static {v5, v4}, Ljava/lang/Math;->max(II)I

    move-result v3

    invoke-static {v2, v3}, Ljava/lang/Math;->min(II)I

    move-result v2

    .line 341
    const/4 v3, -0x2

    invoke-virtual {v0, v2, v3}, Landroid/view/Window;->setLayout(II)V

    .line 342
    const v2, 0x20008

    invoke-virtual {v0, v2}, Landroid/view/Window;->clearFlags(I)V

    .line 343
    const/4 v2, 0x5

    invoke-virtual {v0, v2}, Landroid/view/Window;->setSoftInputMode(I)V

    .line 345
    :cond_277
    invoke-virtual {v14}, Landroid/widget/EditText;->requestFocus()Z

    .line 346
    new-instance v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$5;

    invoke-direct {v0, v1, v14}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$5;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    const-wide/16 v2, 0x50

    invoke-virtual {v14, v0, v2, v3}, Landroid/widget/EditText;->postDelayed(Ljava/lang/Runnable;J)Z
    :try_end_284
    .catchall {:try_start_26 .. :try_end_284} :catchall_285

    .line 362
    goto :goto_2a6

    .line 359
    :catchall_285
    move-exception v0

    .line 360
    const/4 v2, 0x0

    invoke-static {v2}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$102(Z)Z

    .line 361
    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    const-string v3, "openInputDialog failed: "

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v0}, Ljava/lang/Throwable;->getMessage()Ljava/lang/String;

    move-result-object v0

    invoke-virtual {v2, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    const-string v2, "AkaineLPChat73"

    invoke-static {v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I

    .line 363
    :goto_2a6
    return-void

    .line 181
    :cond_2a7
    :goto_2a7
    return-void
.end method
