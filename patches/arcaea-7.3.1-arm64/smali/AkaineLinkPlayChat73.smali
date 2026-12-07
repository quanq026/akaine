.class public final Lorg/cocos2dx/lib/AkaineLinkPlayChat73;
.super Ljava/lang/Object;
.source "AkaineLinkPlayChat73.java"


# static fields
.field private static final MAX_LEN:I = 0x50

.field private static final MAX_QUEUE:I = 0x8

.field private static final TAG:Ljava/lang/String; = "AkaineLPChat73"

.field private static volatile sActive:Z

.field private static volatile sApiOrigin:Ljava/lang/String;

.field private static volatile sDialogOpen:Z

.field private static volatile sLastSeq:I

.field private static final sLock:Ljava/lang/Object;

.field private static volatile sRoomCode:Ljava/lang/String;

.field private static final sSendQueue:Ljava/util/ArrayDeque;
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "Ljava/util/ArrayDeque<",
            "Ljava/lang/String;",
            ">;"
        }
    .end annotation
.end field

.field private static volatile sToken:J

.field private static sWorker:Ljava/lang/Thread;


# direct methods
.method static constructor <clinit>()V
    .registers 3

    .line 43
    new-instance v0, Ljava/lang/Object;

    invoke-direct {v0}, Ljava/lang/Object;-><init>()V

    sput-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    .line 44
    new-instance v0, Ljava/util/ArrayDeque;

    invoke-direct {v0}, Ljava/util/ArrayDeque;-><init>()V

    sput-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    .line 46
    const/4 v0, 0x0

    sput-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    .line 47
    const-wide/16 v1, 0x0

    sput-wide v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    .line 48
    const-string v1, ""

    sput-object v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    .line 49
    sput-object v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sApiOrigin:Ljava/lang/String;

    .line 50
    sput v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    .line 51
    sput-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sDialogOpen:Z

    .line 52
    const/4 v0, 0x0

    sput-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sWorker:Ljava/lang/Thread;

    return-void
.end method

.method private constructor <init>()V
    .registers 1

    .line 54
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method static synthetic access$000()V
    .registers 0

    .line 38
    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->workerLoop()V

    return-void
.end method

.method static synthetic access$100()Z
    .registers 1

    .line 38
    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sDialogOpen:Z

    return v0
.end method

.method static synthetic access$102(Z)Z
    .registers 1

    .line 38
    sput-boolean p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sDialogOpen:Z

    return p0
.end method

.method static synthetic access$200()Z
    .registers 1

    .line 38
    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    return v0
.end method

.method static synthetic access$300()J
    .registers 2

    .line 38
    sget-wide v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    return-wide v0
.end method

.method static synthetic access$400()Ljava/lang/String;
    .registers 1

    .line 38
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    return-object v0
.end method

.method static synthetic access$500(Landroid/app/Activity;Landroid/widget/EditText;)V
    .registers 2

    .line 38
    invoke-static {p0, p1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->hideKeyboardAndRestoreImmersive(Landroid/app/Activity;Landroid/widget/EditText;)V

    return-void
.end method

.method private static deliverValue(Lorg/json/JSONObject;J)V
    .registers 5

    .line 434
    if-eqz p0, :cond_45

    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    if-eqz v0, :cond_45

    sget-wide v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    cmp-long p1, v0, p1

    if-eqz p1, :cond_d

    goto :goto_45

    .line 437
    :cond_d
    const-string p1, "seq"

    sget p2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    invoke-virtual {p0, p1, p2}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I

    move-result p1

    .line 438
    const-string p2, "roomCode"

    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    invoke-virtual {p0, p2, v0}, Lorg/json/JSONObject;->optString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object p2

    .line 439
    const-string v0, "messages"

    invoke-virtual {p0, v0}, Lorg/json/JSONObject;->optJSONArray(Ljava/lang/String;)Lorg/json/JSONArray;

    move-result-object p0

    .line 440
    invoke-static {p0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->encodeMessages(Lorg/json/JSONArray;)Ljava/lang/String;

    move-result-object p0

    .line 441
    sget v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    if-gt p1, v0, :cond_34

    invoke-virtual {p0}, Ljava/lang/String;->length()I

    move-result v0

    if-lez v0, :cond_32

    goto :goto_34

    :cond_32
    const/4 v0, 0x0

    goto :goto_35

    :cond_34
    :goto_34
    const/4 v0, 0x1

    .line 442
    :goto_35
    sget v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    if-le p1, v1, :cond_3b

    .line 443
    sput p1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    .line 445
    :cond_3b
    if-eqz v0, :cond_44

    .line 447
    :try_start_3d
    sget p1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    invoke-static {p2, p1, p0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->nativeOnChatPayload(Ljava/lang/String;ILjava/lang/String;)V
    :try_end_42
    .catchall {:try_start_3d .. :try_end_42} :catchall_43

    .line 449
    goto :goto_44

    .line 448
    :catchall_43
    move-exception p0

    .line 451
    :cond_44
    :goto_44
    return-void

    .line 435
    :cond_45
    :goto_45
    return-void
.end method

.method private static encodeMessages(Lorg/json/JSONArray;)Ljava/lang/String;
    .registers 14

    .line 412
    const-string v0, ""

    if-eqz p0, :cond_8a

    invoke-virtual {p0}, Lorg/json/JSONArray;->length()I

    move-result v1

    if-nez v1, :cond_c

    goto/16 :goto_8a

    .line 415
    :cond_c
    new-instance v1, Ljava/lang/StringBuilder;

    invoke-direct {v1}, Ljava/lang/StringBuilder;-><init>()V

    .line 416
    const/4 v2, 0x0

    move v3, v2

    :goto_13
    invoke-virtual {p0}, Lorg/json/JSONArray;->length()I

    move-result v4

    if-ge v3, v4, :cond_85

    .line 417
    invoke-virtual {p0, v3}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;

    move-result-object v4

    .line 418
    if-nez v4, :cond_20

    .line 419
    goto :goto_82

    .line 421
    :cond_20
    const-string v5, "seq"

    invoke-virtual {v4, v5, v2}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I

    move-result v5

    .line 422
    const-string v6, "playerIndex"

    invoke-virtual {v4, v6, v2}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I

    move-result v6

    .line 423
    const-string v7, "name"

    const-string v8, "Player"

    invoke-virtual {v4, v7, v8}, Lorg/json/JSONObject;->optString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v7

    const/16 v8, 0x9

    const/16 v9, 0x20

    invoke-virtual {v7, v8, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v7

    const/16 v10, 0xa

    invoke-virtual {v7, v10, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v7

    const/16 v11, 0xd

    invoke-virtual {v7, v11, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v7

    .line 424
    const-string v12, "text"

    invoke-virtual {v4, v12, v0}, Lorg/json/JSONObject;->optString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v4

    invoke-virtual {v4, v8, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v4

    invoke-virtual {v4, v10, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v4

    invoke-virtual {v4, v11, v9}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object v4

    .line 425
    if-lez v5, :cond_82

    invoke-virtual {v4}, Ljava/lang/String;->length()I

    move-result v9

    if-nez v9, :cond_63

    .line 426
    goto :goto_82

    .line 428
    :cond_63
    invoke-virtual {v1, v5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v8}, Ljava/lang/StringBuilder;->append(C)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v6}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v8}, Ljava/lang/StringBuilder;->append(C)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v8}, Ljava/lang/StringBuilder;->append(C)Ljava/lang/StringBuilder;

    move-result-object v5

    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v4

    invoke-virtual {v4, v10}, Ljava/lang/StringBuilder;->append(C)Ljava/lang/StringBuilder;

    .line 416
    :cond_82
    :goto_82
    add-int/lit8 v3, v3, 0x1

    goto :goto_13

    .line 430
    :cond_85
    invoke-virtual {v1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p0

    return-object p0

    .line 413
    :cond_8a
    :goto_8a
    return-object v0
.end method

.method public static enqueueSend(Ljava/lang/String;)Z
    .registers 7

    .line 107
    const/4 v0, 0x0

    if-nez p0, :cond_4

    .line 108
    return v0

    .line 110
    :cond_4
    const/16 v1, 0xd

    const/16 v2, 0x20

    invoke-virtual {p0, v1, v2}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object p0

    const/16 v1, 0xa

    invoke-virtual {p0, v1, v2}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object p0

    const/16 v1, 0x9

    invoke-virtual {p0, v1, v2}, Ljava/lang/String;->replace(CC)Ljava/lang/String;

    move-result-object p0

    invoke-virtual {p0}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object p0

    .line 111
    invoke-virtual {p0}, Ljava/lang/String;->length()I

    move-result v1

    if-nez v1, :cond_23

    .line 112
    return v0

    .line 114
    :cond_23
    invoke-virtual {p0}, Ljava/lang/String;->length()I

    move-result v1

    const/16 v2, 0x50

    if-le v1, v2, :cond_2f

    .line 115
    invoke-virtual {p0, v0, v2}, Ljava/lang/String;->substring(II)Ljava/lang/String;

    move-result-object p0

    .line 117
    :cond_2f
    sget-object v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    monitor-enter v1

    .line 118
    :try_start_32
    sget-boolean v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    if-eqz v2, :cond_5c

    sget-wide v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    const-wide/16 v4, 0x0

    cmp-long v2, v2, v4

    if-gtz v2, :cond_3f

    goto :goto_5c

    .line 121
    :cond_3f
    :goto_3f
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v0}, Ljava/util/ArrayDeque;->size()I

    move-result v0

    const/16 v2, 0x8

    if-lt v0, v2, :cond_4f

    .line 122
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v0}, Ljava/util/ArrayDeque;->pollFirst()Ljava/lang/Object;

    goto :goto_3f

    .line 124
    :cond_4f
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v0, p0}, Ljava/util/ArrayDeque;->addLast(Ljava/lang/Object;)V

    .line 125
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    invoke-virtual {p0}, Ljava/lang/Object;->notifyAll()V

    .line 126
    monitor-exit v1

    const/4 p0, 0x1

    return p0

    .line 119
    :cond_5c
    :goto_5c
    monitor-exit v1

    return v0

    .line 127
    :catchall_5e
    move-exception p0

    monitor-exit v1
    :try_end_60
    .catchall {:try_start_32 .. :try_end_60} :catchall_5e

    throw p0
.end method

.method private static getCocosActivity()Landroid/app/Activity;
    .registers 5

    .line 132
    const/4 v0, 0x0

    :try_start_1
    const-string v1, "org.cocos2dx.lib.Cocos2dxHelper"

    invoke-static {v1}, Ljava/lang/Class;->forName(Ljava/lang/String;)Ljava/lang/Class;

    move-result-object v1

    .line 133
    const-string v2, "getActivity"

    const/4 v3, 0x0

    new-array v4, v3, [Ljava/lang/Class;

    invoke-virtual {v1, v2, v4}, Ljava/lang/Class;->getMethod(Ljava/lang/String;[Ljava/lang/Class;)Ljava/lang/reflect/Method;

    move-result-object v1

    .line 134
    new-array v2, v3, [Ljava/lang/Object;

    invoke-virtual {v1, v0, v2}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;

    move-result-object v1

    .line 135
    instance-of v2, v1, Landroid/app/Activity;

    if-eqz v2, :cond_1d

    .line 136
    check-cast v1, Landroid/app/Activity;
    :try_end_1c
    .catchall {:try_start_1 .. :try_end_1c} :catchall_1e

    return-object v1

    .line 139
    :cond_1d
    goto :goto_1f

    .line 138
    :catchall_1e
    move-exception v1

    .line 140
    :goto_1f
    return-object v0
.end method

.method private static hideKeyboardAndRestoreImmersive(Landroid/app/Activity;Landroid/widget/EditText;)V
    .registers 4

    .line 145
    if-eqz p1, :cond_20

    .line 146
    :try_start_2
    invoke-virtual {p1}, Landroid/widget/EditText;->clearFocus()V

    .line 147
    const-string v0, "input_method"

    invoke-virtual {p0, v0}, Landroid/app/Activity;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;

    move-result-object v0

    check-cast v0, Landroid/view/inputmethod/InputMethodManager;

    .line 148
    if-eqz v0, :cond_20

    invoke-virtual {p1}, Landroid/widget/EditText;->getWindowToken()Landroid/os/IBinder;

    move-result-object v1

    if-eqz v1, :cond_20

    .line 149
    invoke-virtual {p1}, Landroid/widget/EditText;->getWindowToken()Landroid/os/IBinder;

    move-result-object p1

    const/4 v1, 0x0

    invoke-virtual {v0, p1, v1}, Landroid/view/inputmethod/InputMethodManager;->hideSoftInputFromWindow(Landroid/os/IBinder;I)Z
    :try_end_1d
    .catchall {:try_start_2 .. :try_end_1d} :catchall_1e

    goto :goto_20

    .line 152
    :catchall_1e
    move-exception p1

    goto :goto_21

    .line 153
    :cond_20
    :goto_20
    nop

    .line 155
    :goto_21
    :try_start_21
    invoke-virtual {p0}, Landroid/app/Activity;->getWindow()Landroid/view/Window;

    move-result-object p1

    if-eqz p1, :cond_30

    invoke-virtual {p0}, Landroid/app/Activity;->getWindow()Landroid/view/Window;

    move-result-object p0

    invoke-virtual {p0}, Landroid/view/Window;->getDecorView()Landroid/view/View;

    move-result-object p0

    goto :goto_31

    :cond_30
    const/4 p0, 0x0

    .line 156
    :goto_31
    if-eqz p0, :cond_38

    .line 157
    const/16 p1, 0x1706

    invoke-virtual {p0, p1}, Landroid/view/View;->setSystemUiVisibility(I)V
    :try_end_38
    .catchall {:try_start_21 .. :try_end_38} :catchall_39

    .line 166
    :cond_38
    goto :goto_3a

    .line 165
    :catchall_39
    move-exception p0

    .line 167
    :goto_3a
    return-void
.end method

.method private static native nativeOnChatPayload(Ljava/lang/String;ILjava/lang/String;)V
.end method

.method private static native nativeOnSendError(I)V
.end method

.method public static openInputDialog()V
    .registers 4

    .line 170
    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    if-eqz v0, :cond_24

    sget-wide v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    const-wide/16 v2, 0x0

    cmp-long v0, v0, v2

    if-gtz v0, :cond_d

    goto :goto_24

    .line 173
    :cond_d
    invoke-static {}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->getCocosActivity()Landroid/app/Activity;

    move-result-object v0

    .line 174
    if-eqz v0, :cond_23

    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z

    move-result v1

    if-eqz v1, :cond_1a

    goto :goto_23

    .line 177
    :cond_1a
    new-instance v1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;

    invoke-direct {v1, v0}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$2;-><init>(Landroid/app/Activity;)V

    invoke-virtual {v0, v1}, Landroid/app/Activity;->runOnUiThread(Ljava/lang/Runnable;)V

    .line 365
    return-void

    .line 175
    :cond_23
    :goto_23
    return-void

    .line 171
    :cond_24
    :goto_24
    return-void
.end method

.method private static postJson(Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;
    .registers 6
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Exception;
        }
    .end annotation

    .line 368
    nop

    .line 370
    const/4 v0, 0x0

    :try_start_2
    new-instance v1, Ljava/net/URL;

    invoke-direct {v1, p0}, Ljava/net/URL;-><init>(Ljava/lang/String;)V

    .line 371
    invoke-virtual {v1}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;

    move-result-object p0

    check-cast p0, Ljava/net/HttpURLConnection;
    :try_end_d
    .catchall {:try_start_2 .. :try_end_d} :catchall_ad

    .line 372
    :try_start_d
    const-string v1, "POST"

    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setRequestMethod(Ljava/lang/String;)V

    .line 373
    const/16 v1, 0xfa0

    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setConnectTimeout(I)V

    .line 374
    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setReadTimeout(I)V

    .line 375
    const/4 v1, 0x1

    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setDoOutput(Z)V

    .line 376
    const/4 v1, 0x0

    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setUseCaches(Z)V

    .line 377
    const-string v1, "Content-Type"

    const-string v2, "application/json; charset=utf-8"

    invoke-virtual {p0, v1, v2}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V

    .line 378
    const-string v1, "Accept"

    const-string v2, "application/json"

    invoke-virtual {p0, v1, v2}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V

    .line 379
    const-string v1, "AppVersion"

    const-string v2, "7.3.1"

    invoke-virtual {p0, v1, v2}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V

    .line 381
    invoke-virtual {p1}, Lorg/json/JSONObject;->toString()Ljava/lang/String;

    move-result-object p1

    sget-object v1, Ljava/nio/charset/StandardCharsets;->UTF_8:Ljava/nio/charset/Charset;

    invoke-virtual {p1, v1}, Ljava/lang/String;->getBytes(Ljava/nio/charset/Charset;)[B

    move-result-object p1

    .line 382
    array-length v1, p1

    invoke-virtual {p0, v1}, Ljava/net/HttpURLConnection;->setFixedLengthStreamingMode(I)V

    .line 383
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->getOutputStream()Ljava/io/OutputStream;

    move-result-object v1

    .line 384
    invoke-virtual {v1, p1}, Ljava/io/OutputStream;->write([B)V

    .line 385
    invoke-virtual {v1}, Ljava/io/OutputStream;->flush()V

    .line 386
    invoke-virtual {v1}, Ljava/io/OutputStream;->close()V

    .line 388
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->getResponseCode()I

    move-result p1

    .line 389
    const/16 v1, 0xc8

    if-lt p1, v1, :cond_63

    const/16 v1, 0x190

    if-ge p1, v1, :cond_63

    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;

    move-result-object p1

    goto :goto_67

    :cond_63
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->getErrorStream()Ljava/io/InputStream;

    move-result-object p1
    :try_end_67
    .catchall {:try_start_d .. :try_end_67} :catchall_aa

    .line 390
    :goto_67
    if-nez p1, :cond_70

    .line 391
    nop

    .line 405
    if-eqz p0, :cond_6f

    .line 406
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->disconnect()V

    .line 391
    :cond_6f
    return-object v0

    .line 393
    :cond_70
    :try_start_70
    new-instance v1, Ljava/io/BufferedReader;

    new-instance v2, Ljava/io/InputStreamReader;

    sget-object v3, Ljava/nio/charset/StandardCharsets;->UTF_8:Ljava/nio/charset/Charset;

    invoke-direct {v2, p1, v3}, Ljava/io/InputStreamReader;-><init>(Ljava/io/InputStream;Ljava/nio/charset/Charset;)V

    invoke-direct {v1, v2}, Ljava/io/BufferedReader;-><init>(Ljava/io/Reader;)V

    .line 394
    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    .line 396
    :goto_81
    invoke-virtual {v1}, Ljava/io/BufferedReader;->readLine()Ljava/lang/String;

    move-result-object v2

    if-eqz v2, :cond_8b

    .line 397
    invoke-virtual {p1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    goto :goto_81

    .line 399
    :cond_8b
    invoke-virtual {v1}, Ljava/io/BufferedReader;->close()V

    .line 400
    invoke-virtual {p1}, Ljava/lang/StringBuilder;->length()I

    move-result v1
    :try_end_92
    .catchall {:try_start_70 .. :try_end_92} :catchall_aa

    if-nez v1, :cond_9b

    .line 401
    nop

    .line 405
    if-eqz p0, :cond_9a

    .line 406
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->disconnect()V

    .line 401
    :cond_9a
    return-object v0

    .line 403
    :cond_9b
    :try_start_9b
    new-instance v0, Lorg/json/JSONObject;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-direct {v0, p1}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    :try_end_a4
    .catchall {:try_start_9b .. :try_end_a4} :catchall_aa

    .line 405
    if-eqz p0, :cond_a9

    .line 406
    invoke-virtual {p0}, Ljava/net/HttpURLConnection;->disconnect()V

    .line 403
    :cond_a9
    return-object v0

    .line 405
    :catchall_aa
    move-exception p1

    move-object v0, p0

    goto :goto_ae

    :catchall_ad
    move-exception p1

    :goto_ae
    if-eqz v0, :cond_b3

    .line 406
    invoke-virtual {v0}, Ljava/net/HttpURLConnection;->disconnect()V

    .line 408
    :cond_b3
    throw p1
.end method

.method public static syncSession(ZLjava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .registers 11

    .line 57
    nop

    .line 58
    const-wide/16 v0, 0x0

    if-eqz p1, :cond_13

    invoke-virtual {p1}, Ljava/lang/String;->length()I

    move-result v2

    if-lez v2, :cond_13

    .line 60
    :try_start_b
    invoke-static {p1}, Ljava/lang/Long;->parseLong(Ljava/lang/String;)J

    move-result-wide v2
    :try_end_f
    .catch Ljava/lang/NumberFormatException; {:try_start_b .. :try_end_f} :catch_10

    .line 63
    goto :goto_14

    .line 61
    :catch_10
    move-exception p1

    .line 62
    move-wide v2, v0

    goto :goto_14

    .line 65
    :cond_13
    move-wide v2, v0

    :goto_14
    if-eqz p2, :cond_17

    goto :goto_19

    :cond_17
    const-string p2, ""

    .line 66
    :goto_19
    const/4 p1, 0x1

    const/4 v4, 0x0

    if-eqz p3, :cond_4a

    const-string v5, "https://"

    invoke-virtual {p3, v5}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z

    move-result v5

    if-nez v5, :cond_2d

    const-string v5, "http://"

    invoke-virtual {p3, v5}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z

    move-result v5

    if-eqz v5, :cond_4a

    .line 67
    :cond_2d
    nop

    .line 68
    :goto_2e
    const-string v5, "/"

    invoke-virtual {p3, v5}, Ljava/lang/String;->endsWith(Ljava/lang/String;)Z

    move-result v5

    if-eqz v5, :cond_40

    .line 69
    invoke-virtual {p3}, Ljava/lang/String;->length()I

    move-result v5

    sub-int/2addr v5, p1

    invoke-virtual {p3, v4, v5}, Ljava/lang/String;->substring(II)Ljava/lang/String;

    move-result-object p3

    goto :goto_2e

    .line 71
    :cond_40
    invoke-virtual {p3}, Ljava/lang/String;->length()I

    move-result v5

    const/16 v6, 0x8

    if-le v5, v6, :cond_4a

    .line 72
    sput-object p3, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sApiOrigin:Ljava/lang/String;

    .line 75
    :cond_4a
    sget-object p3, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    monitor-enter p3

    .line 76
    if-eqz p0, :cond_92

    cmp-long p0, v2, v0

    if-gtz p0, :cond_54

    goto :goto_92

    .line 85
    :cond_54
    :try_start_54
    sget-wide v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    cmp-long p0, v2, v0

    if-nez p0, :cond_62

    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    invoke-virtual {p2, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result p0

    if-nez p0, :cond_69

    .line 86
    :cond_62
    sput v4, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    .line 87
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {p0}, Ljava/util/ArrayDeque;->clear()V

    .line 89
    :cond_69
    sput-boolean p1, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    .line 90
    sput-wide v2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    .line 91
    sput-object p2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    .line 92
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sWorker:Ljava/lang/Thread;

    if-nez p0, :cond_8b

    .line 93
    new-instance p0, Ljava/lang/Thread;

    new-instance p2, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$1;

    invoke-direct {p2}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73$1;-><init>()V

    const-string v0, "AkaineLPChat73"

    invoke-direct {p0, p2, v0}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;Ljava/lang/String;)V

    sput-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sWorker:Ljava/lang/Thread;

    .line 99
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sWorker:Ljava/lang/Thread;

    invoke-virtual {p0, p1}, Ljava/lang/Thread;->setDaemon(Z)V

    .line 100
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sWorker:Ljava/lang/Thread;

    invoke-virtual {p0}, Ljava/lang/Thread;->start()V

    .line 102
    :cond_8b
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    invoke-virtual {p0}, Ljava/lang/Object;->notifyAll()V

    .line 103
    monitor-exit p3

    .line 104
    return-void

    .line 77
    :cond_92
    :goto_92
    sput-boolean v4, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    .line 78
    sput-wide v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    .line 79
    const-string p0, ""

    sput-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sRoomCode:Ljava/lang/String;

    .line 80
    sput v4, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    .line 81
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {p0}, Ljava/util/ArrayDeque;->clear()V

    .line 82
    sget-object p0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    invoke-virtual {p0}, Ljava/lang/Object;->notifyAll()V

    .line 83
    monitor-exit p3

    return-void

    .line 103
    :catchall_a8
    move-exception p0

    monitor-exit p3
    :try_end_aa
    .catchall {:try_start_54 .. :try_end_aa} :catchall_a8

    throw p0
.end method

.method private static workerLoop()V
    .registers 16

    .line 454
    const-wide/16 v3, 0x384

    .line 458
    :goto_2
    nop

    .line 460
    sget-object v5, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    monitor-enter v5

    .line 461
    :goto_6
    :try_start_6
    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    if-eqz v0, :cond_12f

    sget-wide v6, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    const-wide/16 v8, 0x0

    cmp-long v0, v6, v8

    if-lez v0, :cond_12f

    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sApiOrigin:Ljava/lang/String;

    if-eqz v0, :cond_12f

    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sApiOrigin:Ljava/lang/String;

    invoke-virtual {v0}, Ljava/lang/String;->length()I

    move-result v0

    const/16 v6, 0x8

    if-gt v0, v6, :cond_24

    const-wide/16 v1, 0x384

    goto/16 :goto_131

    .line 468
    :cond_24
    sget-wide v6, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    .line 469
    sget v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLastSeq:I

    .line 470
    sget-object v8, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sApiOrigin:Ljava/lang/String;

    .line 471
    sget-object v9, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v9}, Ljava/util/ArrayDeque;->isEmpty()Z

    move-result v9

    if-nez v9, :cond_3b

    .line 472
    sget-object v9, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v9}, Ljava/util/ArrayDeque;->pollFirst()Ljava/lang/Object;

    move-result-object v9

    check-cast v9, Ljava/lang/String;

    goto :goto_3c

    .line 471
    :cond_3b
    const/4 v9, 0x0

    .line 474
    :goto_3c
    monitor-exit v5
    :try_end_3d
    .catchall {:try_start_6 .. :try_end_3d} :catchall_13d

    .line 476
    nop

    .line 478
    const-wide/16 v10, 0x258

    const-wide/16 v12, 0xbb8

    const/4 v5, 0x0

    const/4 v14, -0x1

    if-eqz v9, :cond_a1

    .line 479
    :try_start_46
    new-instance v15, Lorg/json/JSONObject;

    invoke-direct {v15}, Lorg/json/JSONObject;-><init>()V

    .line 480
    const-string v1, "token"

    invoke-static {v6, v7}, Ljava/lang/Long;->toString(J)Ljava/lang/String;

    move-result-object v2

    invoke-virtual {v15, v1, v2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 481
    const-string v1, "text"

    invoke-virtual {v15, v1, v9}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 482
    const-string v1, "since"

    invoke-virtual {v15, v1, v0}, Lorg/json/JSONObject;->put(Ljava/lang/String;I)Lorg/json/JSONObject;

    .line 483
    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {v0, v8}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    const-string v1, "/multiplayer/chat/send"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0, v15}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->postJson(Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;

    move-result-object v0

    .line 484
    if-eqz v0, :cond_8b

    const-string v1, "success"

    invoke-virtual {v0, v1, v5}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;Z)Z

    move-result v1

    if-eqz v1, :cond_8b

    .line 485
    const-string v1, "value"

    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optJSONObject(Ljava/lang/String;)Lorg/json/JSONObject;

    move-result-object v0

    invoke-static {v0, v6, v7}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->deliverValue(Lorg/json/JSONObject;J)V

    .line 486
    const-wide/16 v3, 0x384

    goto :goto_9f

    .line 488
    :cond_8b
    if-eqz v0, :cond_93

    const-string v1, "error_code"

    invoke-virtual {v0, v1, v14}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I

    move-result v14
    :try_end_93
    .catchall {:try_start_46 .. :try_end_93} :catchall_f8

    .line 490
    :cond_93
    :try_start_93
    invoke-static {v14}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->nativeOnSendError(I)V
    :try_end_96
    .catchall {:try_start_93 .. :try_end_96} :catchall_97

    .line 492
    goto :goto_98

    .line 491
    :catchall_97
    move-exception v0

    .line 493
    :goto_98
    const/16 v0, 0x513

    if-ne v14, v0, :cond_9f

    .line 494
    const-wide/16 v0, 0x28a

    move-wide v3, v0

    .line 497
    :cond_9f
    :goto_9f
    goto/16 :goto_2

    .line 500
    :cond_a1
    :try_start_a1
    new-instance v1, Lorg/json/JSONObject;

    invoke-direct {v1}, Lorg/json/JSONObject;-><init>()V

    .line 501
    const-string v2, "token"

    invoke-static {v6, v7}, Ljava/lang/Long;->toString(J)Ljava/lang/String;

    move-result-object v9

    invoke-virtual {v1, v2, v9}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 502
    const-string v2, "since"

    invoke-virtual {v1, v2, v0}, Lorg/json/JSONObject;->put(Ljava/lang/String;I)Lorg/json/JSONObject;

    .line 503
    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {v0, v8}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    const-string v2, "/multiplayer/chat/poll"

    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0, v1}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->postJson(Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;

    move-result-object v0

    .line 504
    if-eqz v0, :cond_e1

    const-string v1, "success"

    invoke-virtual {v0, v1, v5}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;Z)Z

    move-result v1

    if-eqz v1, :cond_e1

    .line 505
    const-string v1, "value"

    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optJSONObject(Ljava/lang/String;)Lorg/json/JSONObject;

    move-result-object v0

    invoke-static {v0, v6, v7}, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->deliverValue(Lorg/json/JSONObject;J)V

    .line 506
    const-wide/16 v0, 0x384

    goto :goto_f6

    .line 508
    :cond_e1
    if-eqz v0, :cond_e9

    const-string v1, "error_code"

    invoke-virtual {v0, v1, v14}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I

    move-result v14

    .line 509
    :cond_e9
    const/16 v0, 0x6c

    if-ne v14, v0, :cond_f0

    const-wide/16 v0, 0x5dc

    goto :goto_f6

    :cond_f0
    add-long v0, v3, v10

    invoke-static {v12, v13, v0, v1}, Ljava/lang/Math;->min(JJ)J

    move-result-wide v0
    :try_end_f6
    .catchall {:try_start_a1 .. :try_end_f6} :catchall_f8

    .line 514
    :goto_f6
    move-wide v3, v0

    goto :goto_101

    .line 511
    :catchall_f8
    move-exception v0

    .line 512
    nop

    .line 513
    add-long/2addr v3, v10

    invoke-static {v12, v13, v3, v4}, Ljava/lang/Math;->min(JJ)J

    move-result-wide v0

    const/4 v5, 0x1

    move-wide v3, v0

    .line 516
    :goto_101
    if-eqz v5, :cond_107

    move-wide v8, v3

    const-wide/16 v1, 0x384

    goto :goto_10d

    :cond_107
    const-wide/16 v1, 0x384

    invoke-static {v1, v2, v3, v4}, Ljava/lang/Math;->max(JJ)J

    move-result-wide v8

    .line 517
    :goto_10d
    sget-object v10, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    monitor-enter v10

    .line 518
    :try_start_110
    sget-boolean v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sActive:Z

    if-eqz v0, :cond_129

    sget-wide v11, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sToken:J

    cmp-long v0, v11, v6

    if-nez v0, :cond_129

    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sSendQueue:Ljava/util/ArrayDeque;

    invoke-virtual {v0}, Ljava/util/ArrayDeque;->isEmpty()Z

    move-result v0
    :try_end_120
    .catchall {:try_start_110 .. :try_end_120} :catchall_12c

    if-eqz v0, :cond_129

    .line 520
    :try_start_122
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    invoke-virtual {v0, v8, v9}, Ljava/lang/Object;->wait(J)V
    :try_end_127
    .catch Ljava/lang/InterruptedException; {:try_start_122 .. :try_end_127} :catch_128
    .catchall {:try_start_122 .. :try_end_127} :catchall_12c

    .line 522
    goto :goto_129

    .line 521
    :catch_128
    move-exception v0

    .line 524
    :cond_129
    :goto_129
    :try_start_129
    monitor-exit v10

    .line 525
    goto/16 :goto_2

    .line 524
    :catchall_12c
    move-exception v0

    monitor-exit v10
    :try_end_12e
    .catchall {:try_start_129 .. :try_end_12e} :catchall_12c

    throw v0

    .line 461
    :cond_12f
    const-wide/16 v1, 0x384

    .line 462
    :goto_131
    nop

    .line 464
    :try_start_132
    sget-object v0, Lorg/cocos2dx/lib/AkaineLinkPlayChat73;->sLock:Ljava/lang/Object;

    invoke-virtual {v0}, Ljava/lang/Object;->wait()V
    :try_end_137
    .catch Ljava/lang/InterruptedException; {:try_start_132 .. :try_end_137} :catch_138
    .catchall {:try_start_132 .. :try_end_137} :catchall_13d

    goto :goto_139

    .line 465
    :catch_138
    move-exception v0

    .line 466
    :goto_139
    nop

    .line 461
    move-wide v3, v1

    goto/16 :goto_6

    .line 474
    :catchall_13d
    move-exception v0

    :try_start_13e
    monitor-exit v5
    :try_end_13f
    .catchall {:try_start_13e .. :try_end_13f} :catchall_13d

    throw v0
.end method
