.class final Lorg/cocos2dx/lib/AkaineReplay73;
.super Ljava/lang/Object;

.method private static native prepareNative()V
.end method

.method static prepare()V
    .registers 1

    :try_start
    const-string v0, "akaine_replay73"
    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V
    invoke-static {}, Lorg/cocos2dx/lib/AkaineReplay73;->prepareNative()V
    :try_end
    .catch Ljava/lang/LinkageError; {:try_start .. :try_end} :failed
    return-void

    :failed
    move-exception v0
    return-void
.end method
