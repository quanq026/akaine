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

    .line 170
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public run()V
    .registers 8

    .line 173
    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$100()Z

    move-result v0

    if-nez v0, :cond_110

    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$200()Z

    move-result v0

    if-eqz v0, :cond_110

    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$300()J

    move-result-wide v0

    const-wide/16 v2, 0x0

    cmp-long v0, v0, v2

    if-lez v0, :cond_110

    iget-object v0, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z

    move-result v0

    if-eqz v0, :cond_20

    goto/16 :goto_110

    .line 176
    :cond_20
    const/4 v0, 0x1

    invoke-static {v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$102(Z)Z

    .line 178
    const/4 v1, 0x0

    :try_start_25
    iget-object v2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-virtual {v2}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;

    move-result-object v2

    invoke-virtual {v2}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;

    move-result-object v2

    iget v2, v2, Landroid/util/DisplayMetrics;->density:F

    .line 179
    const/high16 v3, 0x41a00000    # 20.0f

    mul-float/2addr v3, v2

    float-to-int v3, v3

    .line 180
    const/high16 v4, 0x41200000    # 10.0f

    mul-float/2addr v2, v4

    float-to-int v2, v2

    .line 182
    new-instance v4, Landroid/widget/EditText;

    iget-object v5, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v4, v5}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V

    .line 183
    invoke-virtual {v4, v0}, Landroid/widget/EditText;->setSingleLine(Z)V

    .line 184
    const/16 v5, 0x4001

    invoke-virtual {v4, v5}, Landroid/widget/EditText;->setInputType(I)V

    .line 185
    const v5, 0x10000004

    invoke-virtual {v4, v5}, Landroid/widget/EditText;->setImeOptions(I)V

    .line 186
    new-array v0, v0, [Landroid/text/InputFilter;

    new-instance v5, Landroid/text/InputFilter$LengthFilter;

    const/16 v6, 0x50

    invoke-direct {v5, v6}, Landroid/text/InputFilter$LengthFilter;-><init>(I)V

    aput-object v5, v0, v1

    invoke-virtual {v4, v0}, Landroid/widget/EditText;->setFilters([Landroid/text/InputFilter;)V

    .line 187
    const-string v0, "Type message (max 80 chars)..."

    invoke-virtual {v4, v0}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V

    .line 188
    const/4 v0, -0x1

    invoke-virtual {v4, v0}, Landroid/widget/EditText;->setTextColor(I)V

    .line 189
    const v5, -0x4f4738

    invoke-virtual {v4, v5}, Landroid/widget/EditText;->setHintTextColor(I)V

    .line 191
    new-instance v5, Landroid/widget/FrameLayout;

    iget-object v6, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    invoke-direct {v5, v6}, Landroid/widget/FrameLayout;-><init>(Landroid/content/Context;)V

    .line 192
    invoke-virtual {v5, v3, v2, v3, v2}, Landroid/widget/FrameLayout;->setPadding(IIII)V

    .line 193
    new-instance v2, Landroid/widget/FrameLayout$LayoutParams;

    const/4 v3, -0x2

    invoke-direct {v2, v0, v3}, Landroid/widget/FrameLayout$LayoutParams;-><init>(II)V

    invoke-virtual {v5, v4, v2}, Landroid/widget/FrameLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    .line 197
    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$400()Ljava/lang/String;

    move-result-object v0

    .line 198
    if-eqz v0, :cond_a4

    invoke-virtual {v0}, Ljava/lang/String;->length()I

    move-result v2

    if-lez v2, :cond_a4

    .line 199
    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    const-string v3, "Link Play Chat ["

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    const-string v2, "]"

    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    goto :goto_a6

    .line 200
    :cond_a4
    const-string v0, "Link Play Chat"

    .line 202
    :goto_a6
    new-instance v2, Landroid/app/AlertDialog$Builder;

    iget-object v3, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    const v6, 0x10302d1

    invoke-direct {v2, v3, v6}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;I)V

    .line 204
    invoke-virtual {v2, v0}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;

    .line 205
    invoke-virtual {v2, v5}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;

    .line 206
    const-string v0, "Send"

    new-instance v3, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;

    invoke-direct {v3, p0, v4}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    invoke-virtual {v2, v0, v3}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;

    .line 214
    const-string v0, "Cancel"

    new-instance v3, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;

    invoke-direct {v3, p0, v4}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    invoke-virtual {v2, v0, v3}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;

    .line 221
    invoke-virtual {v2}, Landroid/app/AlertDialog$Builder;->create()Landroid/app/AlertDialog;

    move-result-object v0

    .line 222
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;

    invoke-direct {v2, p0, v4, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;Landroid/app/AlertDialog;)V

    invoke-virtual {v4, v2}, Landroid/widget/EditText;->setOnEditorActionListener(Landroid/widget/TextView$OnEditorActionListener;)V

    .line 240
    new-instance v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$4;

    invoke-direct {v2, p0, v4}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$4;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    invoke-virtual {v0, v2}, Landroid/app/AlertDialog;->setOnDismissListener(Landroid/content/DialogInterface$OnDismissListener;)V

    .line 247
    invoke-virtual {v0}, Landroid/app/AlertDialog;->show()V

    .line 248
    invoke-virtual {v4}, Landroid/widget/EditText;->requestFocus()Z

    .line 249
    new-instance v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$5;

    invoke-direct {v0, p0, v4}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$5;-><init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V

    const-wide/16 v2, 0x50

    invoke-virtual {v4, v0, v2, v3}, Landroid/widget/EditText;->postDelayed(Ljava/lang/Runnable;J)Z
    :try_end_ee
    .catchall {:try_start_25 .. :try_end_ee} :catchall_ef

    .line 265
    goto :goto_10f

    .line 262
    :catchall_ef
    move-exception v0

    .line 263
    invoke-static {v1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$102(Z)Z

    .line 264
    new-instance v1, Ljava/lang/StringBuilder;

    invoke-direct {v1}, Ljava/lang/StringBuilder;-><init>()V

    const-string v2, "openInputDialog failed: "

    invoke-virtual {v1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v1

    invoke-virtual {v0}, Ljava/lang/Throwable;->getMessage()Ljava/lang/String;

    move-result-object v0

    invoke-virtual {v1, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    const-string v1, "AkaineLPChat73"

    invoke-static {v1, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I

    .line 266
    :goto_10f
    return-void

    .line 174
    :cond_110
    :goto_110
    return-void
.end method
