package org.cocos2dx.lib;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.InputFilter;
import android.text.InputType;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import org.json.JSONArray;
import org.json.JSONObject;

public final class AkaineLinkPlayChat73 {
    private static final String TAG = "AkaineLPChat73";
    private static final int MAX_LEN = 80;
    private static final int MAX_QUEUE = 8;

    private static final Object sLock = new Object();
    private static final ArrayDeque<String> sSendQueue = new ArrayDeque<String>();

    private static volatile boolean sActive = false;
    private static volatile long sToken = 0L;
    private static volatile String sRoomCode = "";
    private static volatile String sApiOrigin = "";
    private static volatile int sLastSeq = 0;
    private static volatile boolean sDialogOpen = false;
    private static Thread sWorker = null;

    private AkaineLinkPlayChat73() {}

    public static void syncSession(boolean active, String tokenStr, String roomCode, String apiOrigin) {
        long tok = 0L;
        if (tokenStr != null && tokenStr.length() > 0) {
            try {
                tok = Long.parseLong(tokenStr);
            } catch (NumberFormatException ignored) {
                tok = 0L;
            }
        }
        String code = roomCode != null ? roomCode : "";
        if (apiOrigin != null && (apiOrigin.startsWith("https://") || apiOrigin.startsWith("http://"))) {
            String clean = apiOrigin;
            while (clean.endsWith("/")) {
                clean = clean.substring(0, clean.length() - 1);
            }
            if (clean.length() > 8) {
                sApiOrigin = clean;
            }
        }
        synchronized (sLock) {
            if (!active || tok <= 0L) {
                sActive = false;
                sToken = 0L;
                sRoomCode = "";
                sLastSeq = 0;
                sSendQueue.clear();
                sLock.notifyAll();
                return;
            }
            if (tok != sToken || !code.equals(sRoomCode)) {
                sLastSeq = 0;
                sSendQueue.clear();
            }
            sActive = true;
            sToken = tok;
            sRoomCode = code;
            if (sWorker == null) {
                sWorker = new Thread(new Runnable() {
                    @Override
                    public void run() {
                        workerLoop();
                    }
                }, "AkaineLPChat73");
                sWorker.setDaemon(true);
                sWorker.start();
            }
            sLock.notifyAll();
        }
    }

    public static boolean enqueueSend(String rawText) {
        if (rawText == null) {
            return false;
        }
        String clean = rawText.replace('\r', ' ').replace('\n', ' ').replace('\t', ' ').trim();
        if (clean.length() == 0) {
            return false;
        }
        if (clean.length() > MAX_LEN) {
            clean = clean.substring(0, MAX_LEN);
        }
        synchronized (sLock) {
            if (!sActive || sToken <= 0L) {
                return false;
            }
            while (sSendQueue.size() >= MAX_QUEUE) {
                sSendQueue.pollFirst();
            }
            sSendQueue.addLast(clean);
            sLock.notifyAll();
            return true;
        }
    }

    private static Activity getCocosActivity() {
        try {
            Class<?> cls = Class.forName("org.cocos2dx.lib.Cocos2dxHelper");
            Method m = cls.getMethod("getActivity");
            Object obj = m.invoke(null);
            if (obj instanceof Activity) {
                return (Activity) obj;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static void hideKeyboardAndRestoreImmersive(Activity act, EditText et) {
        try {
            if (et != null) {
                et.clearFocus();
                InputMethodManager imm = (InputMethodManager) act.getSystemService(Context.INPUT_METHOD_SERVICE);
                if (imm != null && et.getWindowToken() != null) {
                    imm.hideSoftInputFromWindow(et.getWindowToken(), 0);
                }
            }
        } catch (Throwable ignored) {
        }
        try {
            View decor = act.getWindow() != null ? act.getWindow().getDecorView() : null;
            if (decor != null) {
                decor.setSystemUiVisibility(
                        View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_FULLSCREEN);
            }
        } catch (Throwable ignored) {
        }
    }

    public static void openInputDialog() {
        if (!sActive || sToken <= 0L) {
            return;
        }
        final Activity act = getCocosActivity();
        if (act == null || act.isFinishing()) {
            return;
        }
        act.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (sDialogOpen || !sActive || sToken <= 0L || act.isFinishing()) {
                    return;
                }
                sDialogOpen = true;
                try {
                    final float density = act.getResources().getDisplayMetrics().density;
                    final int screenW = act.getResources().getDisplayMetrics().widthPixels;
                    final int dp6 = Math.round(6f * density);
                    final int dp8 = Math.round(8f * density);
                    final int dp10 = Math.round(10f * density);
                    final int dp12 = Math.round(12f * density);
                    final int dp14 = Math.round(14f * density);
                    final int dp18 = Math.round(18f * density);
                    final int dp20 = Math.round(20f * density);
                    final int stroke1 = Math.max(1, Math.round(1.0f * density));
                    final int stroke15 = Math.max(2, Math.round(1.5f * density));

                    GradientDrawable cardBg = new GradientDrawable();
                    cardBg.setColor(0xF21E182B);
                    cardBg.setCornerRadius(dp10);
                    cardBg.setStroke(stroke15, 0xFFA896CC);

                    LinearLayout card = new LinearLayout(act);
                    card.setOrientation(LinearLayout.VERTICAL);
                    card.setBackground(cardBg);
                    card.setPadding(dp18, dp14, dp18, dp14);

                    String room = sRoomCode;
                    String title = (room != null && room.length() > 0)
                            ? ("LINK PLAY CHAT  [" + room + "]")
                            : "LINK PLAY CHAT";

                    TextView hdr = new TextView(act);
                    hdr.setText(title);
                    hdr.setTextColor(0xFFE2D2FF);
                    hdr.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
                    hdr.setTypeface(Typeface.DEFAULT_BOLD);
                    hdr.setLetterSpacing(0.06f);
                    LinearLayout.LayoutParams hdrLp = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT);
                    hdrLp.bottomMargin = dp10;
                    card.addView(hdr, hdrLp);

                    GradientDrawable inputBg = new GradientDrawable();
                    inputBg.setColor(0xFF120E1C);
                    inputBg.setCornerRadius(dp6);
                    inputBg.setStroke(stroke1, 0xFF6E5C94);

                    final EditText input = new EditText(act);
                    input.setSingleLine(true);
                    input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
                    input.setImeOptions(EditorInfo.IME_ACTION_SEND | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
                    input.setFilters(new InputFilter[] { new InputFilter.LengthFilter(MAX_LEN) });
                    input.setHint("Type message (max 80 chars)...");
                    input.setTextColor(0xFFF7F4FF);
                    input.setHintTextColor(0xFF9586B5);
                    input.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
                    input.setBackground(inputBg);
                    input.setPadding(dp12, dp10, dp12, dp10);
                    card.addView(input, new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT));

                    LinearLayout btnRow = new LinearLayout(act);
                    btnRow.setOrientation(LinearLayout.HORIZONTAL);
                    btnRow.setGravity(Gravity.END);
                    LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT);
                    rowLp.topMargin = dp14;
                    card.addView(btnRow, rowLp);

                    GradientDrawable cancelBg = new GradientDrawable();
                    cancelBg.setColor(0xFF2B233D);
                    cancelBg.setCornerRadius(dp6);
                    cancelBg.setStroke(stroke1, 0xFF6A5B8A);

                    TextView cancelBtn = new TextView(act);
                    cancelBtn.setText("Cancel");
                    cancelBtn.setTextColor(0xFFD4C8EC);
                    cancelBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
                    cancelBtn.setGravity(Gravity.CENTER);
                    cancelBtn.setBackground(cancelBg);
                    cancelBtn.setPadding(dp20, dp8, dp20, dp8);
                    cancelBtn.setClickable(true);
                    btnRow.addView(cancelBtn, new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.WRAP_CONTENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT));

                    GradientDrawable sendBg = new GradientDrawable();
                    sendBg.setColor(0xFF5D438C);
                    sendBg.setCornerRadius(dp6);
                    sendBg.setStroke(stroke1, 0xFFC6B2F0);

                    TextView sendBtn = new TextView(act);
                    sendBtn.setText("Send");
                    sendBtn.setTextColor(Color.WHITE);
                    sendBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
                    sendBtn.setTypeface(Typeface.DEFAULT_BOLD);
                    sendBtn.setGravity(Gravity.CENTER);
                    sendBtn.setBackground(sendBg);
                    sendBtn.setPadding(dp20, dp8, dp20, dp8);
                    sendBtn.setClickable(true);
                    LinearLayout.LayoutParams sendLp = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.WRAP_CONTENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT);
                    sendLp.leftMargin = dp10;
                    btnRow.addView(sendBtn, sendLp);

                    AlertDialog.Builder builder = new AlertDialog.Builder(
                            act, android.R.style.Theme_DeviceDefault_Dialog_Alert);
                    builder.setView(card);

                    final AlertDialog dialog = builder.create();
                    cancelBtn.setOnClickListener(new View.OnClickListener() {
                        @Override
                        public void onClick(View v) {
                            hideKeyboardAndRestoreImmersive(act, input);
                            dialog.dismiss();
                        }
                    });
                    sendBtn.setOnClickListener(new View.OnClickListener() {
                        @Override
                        public void onClick(View v) {
                            String txt = input.getText() != null ? input.getText().toString() : "";
                            hideKeyboardAndRestoreImmersive(act, input);
                            enqueueSend(txt);
                            dialog.dismiss();
                        }
                    });
                    input.setOnEditorActionListener(new TextView.OnEditorActionListener() {
                        @Override
                        public boolean onEditorAction(TextView v, int actionId, KeyEvent event) {
                            boolean isSend = (actionId == EditorInfo.IME_ACTION_SEND)
                                    || (actionId == EditorInfo.IME_ACTION_DONE)
                                    || (event != null
                                            && event.getKeyCode() == KeyEvent.KEYCODE_ENTER
                                            && event.getAction() == KeyEvent.ACTION_UP);
                            if (isSend) {
                                String txt = input.getText() != null ? input.getText().toString() : "";
                                hideKeyboardAndRestoreImmersive(act, input);
                                enqueueSend(txt);
                                dialog.dismiss();
                                return true;
                            }
                            return false;
                        }
                    });
                    dialog.setOnDismissListener(new DialogInterface.OnDismissListener() {
                        @Override
                        public void onDismiss(DialogInterface d) {
                            hideKeyboardAndRestoreImmersive(act, input);
                            sDialogOpen = false;
                        }
                    });
                    dialog.show();
                    Window win = dialog.getWindow();
                    if (win != null) {
                        win.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
                        int targetW = Math.min(Math.round(460f * density), Math.max(Math.round(280f * density), screenW - Math.round(36f * density)));
                        win.setLayout(targetW, ViewGroup.LayoutParams.WRAP_CONTENT);
                        win.clearFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM);
                        win.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE);
                    }
                    input.requestFocus();
                    input.postDelayed(new Runnable() {
                        @Override
                        public void run() {
                            try {
                                InputMethodManager imm = (InputMethodManager) act.getSystemService(
                                        Context.INPUT_METHOD_SERVICE);
                                if (imm != null) {
                                    imm.showSoftInput(input, InputMethodManager.SHOW_IMPLICIT);
                                }
                            } catch (Throwable ignored) {
                            }
                        }
                    }, 80L);
                } catch (Throwable t) {
                    sDialogOpen = false;
                    Log.w(TAG, "openInputDialog failed: " + t.getMessage());
                }
            }
        });
    }

    private static JSONObject postJson(String urlStr, JSONObject payload) throws Exception {
        HttpURLConnection conn = null;
        try {
            URL url = new URL(urlStr);
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(4000);
            conn.setReadTimeout(4000);
            conn.setDoOutput(true);
            conn.setUseCaches(false);
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            conn.setRequestProperty("Accept", "application/json");
            conn.setRequestProperty("AppVersion", "7.3.1");

            byte[] body = payload.toString().getBytes(StandardCharsets.UTF_8);
            conn.setFixedLengthStreamingMode(body.length);
            OutputStream os = conn.getOutputStream();
            os.write(body);
            os.flush();
            os.close();

            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 400) ? conn.getInputStream() : conn.getErrorStream();
            if (is == null) {
                return null;
            }
            BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) {
                sb.append(line);
            }
            br.close();
            if (sb.length() == 0) {
                return null;
            }
            return new JSONObject(sb.toString());
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private static String encodeMessages(JSONArray arr) {
        if (arr == null || arr.length() == 0) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject m = arr.optJSONObject(i);
            if (m == null) {
                continue;
            }
            int seq = m.optInt("seq", 0);
            int pIdx = m.optInt("playerIndex", 0);
            String name = m.optString("name", "Player").replace('\t', ' ').replace('\n', ' ').replace('\r', ' ');
            String text = m.optString("text", "").replace('\t', ' ').replace('\n', ' ').replace('\r', ' ');
            if (seq <= 0 || text.length() == 0) {
                continue;
            }
            sb.append(seq).append('\t').append(pIdx).append('\t').append(name).append('\t').append(text).append('\n');
        }
        return sb.toString();
    }

    private static void deliverValue(JSONObject value, long reqTok) {
        if (value == null || !sActive || sToken != reqTok) {
            return;
        }
        int seq = value.optInt("seq", sLastSeq);
        String room = value.optString("roomCode", sRoomCode);
        JSONArray msgs = value.optJSONArray("messages");
        String encoded = encodeMessages(msgs);
        boolean changed = (seq > sLastSeq) || (encoded.length() > 0);
        if (seq > sLastSeq) {
            sLastSeq = seq;
        }
        if (changed) {
            try {
                nativeOnChatPayload(room, sLastSeq, encoded);
            } catch (Throwable ignored) {
            }
        }
    }

    private static void workerLoop() {
        long backoffMs = 900L;
        while (true) {
            long tok;
            int since;
            String toSend = null;
            String origin;
            synchronized (sLock) {
                while (!sActive || sToken <= 0L || sApiOrigin == null || sApiOrigin.length() <= 8) {
                    backoffMs = 900L;
                    try {
                        sLock.wait();
                    } catch (InterruptedException ignored) {
                    }
                }
                tok = sToken;
                since = sLastSeq;
                origin = sApiOrigin;
                if (!sSendQueue.isEmpty()) {
                    toSend = sSendQueue.pollFirst();
                }
            }

            boolean networkError = false;
            try {
                if (toSend != null) {
                    JSONObject req = new JSONObject();
                    req.put("token", Long.toString(tok));
                    req.put("text", toSend);
                    req.put("since", since);
                    JSONObject resp = postJson(origin + "/multiplayer/chat/send", req);
                    if (resp != null && resp.optBoolean("success", false)) {
                        deliverValue(resp.optJSONObject("value"), tok);
                        backoffMs = 900L;
                    } else {
                        int err = resp != null ? resp.optInt("error_code", -1) : -1;
                        try {
                            nativeOnSendError(err);
                        } catch (Throwable ignored) {
                        }
                        if (err == 1299) {
                            backoffMs = 650L;
                        }
                    }
                    continue;
                }

                JSONObject req = new JSONObject();
                req.put("token", Long.toString(tok));
                req.put("since", since);
                JSONObject resp = postJson(origin + "/multiplayer/chat/poll", req);
                if (resp != null && resp.optBoolean("success", false)) {
                    deliverValue(resp.optJSONObject("value"), tok);
                    backoffMs = 900L;
                } else {
                    int err = resp != null ? resp.optInt("error_code", -1) : -1;
                    backoffMs = (err == 108) ? 1500L : Math.min(3000L, backoffMs + 600L);
                }
            } catch (Throwable t) {
                networkError = true;
                backoffMs = Math.min(3000L, backoffMs + 600L);
            }

            long waitMs = networkError ? backoffMs : Math.max(900L, backoffMs);
            synchronized (sLock) {
                if (sActive && sToken == tok && sSendQueue.isEmpty()) {
                    try {
                        sLock.wait(waitMs);
                    } catch (InterruptedException ignored) {
                    }
                }
            }
        }
    }

    private static native void nativeOnChatPayload(String roomCode, int seq, String lines);
    private static native void nativeOnSendError(int errorCode);
}
