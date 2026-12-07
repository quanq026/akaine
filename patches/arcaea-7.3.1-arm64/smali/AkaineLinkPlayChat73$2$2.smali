.class Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;
.super Ljava/lang/Object;
.source "AkaineLinkPlayChat73.java"

# interfaces
.implements Landroid/view/View$OnClickListener;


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

    .line 302
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iput-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    iput-object p3, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$dialog:Landroid/app/AlertDialog;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public onClick(Landroid/view/View;)V
    .registers 4

    .line 305
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    if-eqz p1, :cond_13

    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    invoke-virtual {p1}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object p1

    goto :goto_15

    :cond_13
    const-string p1, ""

    .line 306
    :goto_15
    iget-object v0, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iget-object v0, v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    iget-object v1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    invoke-static {v0, v1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$500(Landroid/app/Activity;Landroid/widget/EditText;)V

    .line 307
    invoke-static {p1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->enqueueSend(Ljava/lang/String;)Z

    .line 308
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$dialog:Landroid/app/AlertDialog;

    invoke-virtual {p1}, Landroid/app/AlertDialog;->dismiss()V

    .line 309
    return-void
.end method
