.class final Lorg/cocos2dx/lib/AkaineCli73;
.super Ljava/lang/Object;

.field private static enabled:Z

.method static constructor <clinit>()V
    .registers 1

    :try_start_0
    const-string v0, "akaine_cli73"

    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V

    const/4 v0, 0x1

    sput-boolean v0, Lorg/cocos2dx/lib/AkaineCli73;->enabled:Z
    :try_end_7
    .catch Ljava/lang/LinkageError; {:try_start_0 .. :try_end_7} :catch_8

    return-void

    :catch_8
    move-exception v0

    return-void
.end method

.method static poll()V
    .registers 1

    sget-boolean v0, Lorg/cocos2dx/lib/AkaineCli73;->enabled:Z

    if-eqz v0, :cond_7

    invoke-static {}, Lorg/cocos2dx/lib/AkaineCli73;->pollNative()V

    :cond_7
    return-void
.end method

.method private static native pollNative()V
.end method
