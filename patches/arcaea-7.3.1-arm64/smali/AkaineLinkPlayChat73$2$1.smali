.class Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;
.super Ljava/lang/Object;
.source "AkaineLinkPlayChat73.java"

# interfaces
.implements Landroid/content/DialogInterface$OnClickListener;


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

.field final synthetic val$input:Landroid/widget/EditText;


# direct methods
.method constructor <init>(Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;Landroid/widget/EditText;)V
    .registers 3
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "()V"
        }
    .end annotation

    .line 206
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iput-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->val$input:Landroid/widget/EditText;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public onClick(Landroid/content/DialogInterface;I)V
    .registers 4

    .line 209
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    if-eqz p1, :cond_13

    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->val$input:Landroid/widget/EditText;

    invoke-virtual {p1}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object p1

    invoke-virtual {p1}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object p1

    goto :goto_15

    :cond_13
    const-string p1, ""

    .line 210
    :goto_15
    iget-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iget-object p2, p2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    iget-object v0, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$1;->val$input:Landroid/widget/EditText;

    invoke-static {p2, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$500(Landroid/app/Activity;Landroid/widget/EditText;)V

    .line 211
    invoke-static {p1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->enqueueSend(Ljava/lang/String;)Z

    .line 212
    return-void
.end method
