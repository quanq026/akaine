.class Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;
.super Ljava/lang/Object;
.source "AkaineLinkPlayChat73.java"

# interfaces
.implements Landroid/widget/TextView$OnEditorActionListener;


# annotations
.annotation system Ldalvik/annotation/EnclosingMethod;
    value = Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->run()V
.end annotation

.annotation system Ldalvik/annotation/InnerClass;
    accessFlags = 0x0
    name = null
.end annotation


# instance fields
.field final synthetic this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

.field final synthetic val$dialog:Landroid/app/AlertDialog;

.field final synthetic val$input:Landroid/widget/EditText;


# direct methods
.method constructor <init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;Landroid/app/AlertDialog;)V
    .registers 4
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "()V"
        }
    .end annotation

    .line 222
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iput-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$input:Landroid/widget/EditText;

    iput-object p3, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$dialog:Landroid/app/AlertDialog;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public onEditorAction(Landroid/widget/TextView;ILandroid/view/KeyEvent;)Z
    .registers 6

    .line 225
    const/4 p1, 0x4

    const/4 v0, 0x0

    const/4 v1, 0x1

    if-eq p2, p1, :cond_1b

    const/4 p1, 0x6

    if-eq p2, p1, :cond_1b

    if-eqz p3, :cond_19

    .line 228
    invoke-virtual {p3}, Landroid/view/KeyEvent;->getKeyCode()I

    move-result p1

    const/16 p2, 0x42

    if-ne p1, p2, :cond_19

    .line 229
    invoke-virtual {p3}, Landroid/view/KeyEvent;->getAction()I

    move-result p1

    if-ne p1, v1, :cond_19

    goto :goto_1b

    :cond_19
    move p1, v0

    goto :goto_1c

    :cond_1b
    :goto_1b
    move p1, v1

    .line 230
    :goto_1c
    if-eqz p1, :cond_45

    .line 231
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    if-eqz p1, :cond_31

    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    invoke-virtual {p1}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object p1

    goto :goto_33

    :cond_31
    const-string p1, ""

    .line 232
    :goto_33
    iget-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iget-object p2, p2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    iget-object p3, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$input:Landroid/widget/EditText;

    invoke-static {p2, p3}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$500(Landroid/app/Activity;Landroid/widget/EditText;)V

    .line 233
    invoke-static {p1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->enqueueSend(Ljava/lang/String;)Z

    .line 234
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$3;->val$dialog:Landroid/app/AlertDialog;

    invoke-virtual {p1}, Landroid/app/AlertDialog;->dismiss()V

    .line 235
    return v1

    .line 237
    :cond_45
    return v0
.end method
