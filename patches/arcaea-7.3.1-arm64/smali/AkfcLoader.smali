.class public Llow/moe/AkfcLoader;
.super Ljava/lang/Object;

.method public constructor <init>()V
    .registers 1

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method public static close()V
    .registers 1

    :try_start_0
    invoke-static {}, Llow/moe/AkfcLoader;->wipeDecrypted()V
    :try_end_3
    .catch Ljava/lang/LinkageError; {:try_start_0 .. :try_end_3} :catch_4

    return-void

    :catch_4
    move-exception v0

    return-void
.end method

.method public static init()V
    .registers 1

    :try_start_0
    const-string v0, "akfcloader"

    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V

    invoke-static {}, Llow/moe/AkfcLoader;->installHooks()Z
    :try_end_8
    .catch Ljava/lang/UnsatisfiedLinkError; {:try_start_0 .. :try_end_8} :catch_9

    return-void

    :catch_9
    move-exception v0

    return-void
.end method

.method public static native installHooks()Z
.end method

.method public static native wipeDecrypted()V
.end method
