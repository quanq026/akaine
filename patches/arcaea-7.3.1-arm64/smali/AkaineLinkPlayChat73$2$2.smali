.class Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;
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

    .line 214
    iput-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iput-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public onClick(Landroid/content/DialogInterface;I)V
    .registers 3

    .line 217
    iget-object p1, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->this$0:Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    iget-object p1, p1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;->val$act:Landroid/app/Activity;

    iget-object p2, p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2$2;->val$input:Landroid/widget/EditText;

    invoke-static {p1, p2}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->access$500(Landroid/app/Activity;Landroid/widget/EditText;)V

    .line 218
    return-void
.end method
