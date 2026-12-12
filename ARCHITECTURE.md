# Voice Agent Architecture Record — "Trợ lý Sơ cứu"

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn chữ `TODO`.

## 1. System overview

**Domain:** hướng dẫn sơ cứu ban đầu (first aid) bằng giọng nói, tổng hợp từ hướng dẫn sơ cấp cứu
của Hội Chữ thập đỏ Việt Nam và khuyến cáo hồi sinh tim phổi AHA / ERC (`knowledge/faq.md`, 21 mục).

**Người dùng mục tiêu:** sinh viên, người không có chuyên môn y tế, cần hỏi nhanh "phải làm gì
ngay bây giờ" khi gặp tình huống như bỏng, chảy máu, hóc dị vật, ngất, điện giật, đuối nước.
Hỏi bằng giọng nói vì lúc đó tay thường đang bận.

**Phạm vi trả lời:** số điện thoại khẩn cấp, CPR, AED, hóc dị vật (người lớn, trẻ dưới 1 tuổi),
bỏng, cầm máu, chảy máu cam, đột quỵ, ngất, tư thế nằm nghiêng an toàn, co giật, điện giật, đuối
nước, rắn cắn, ong đốt, say nắng, gãy xương, bong gân, ngộ độc hoá chất, hộp sơ cứu.
**Ngoài phạm vi:** chẩn đoán bệnh, kê thuốc, mọi chủ đề không phải sơ cứu (giá vàng, thời tiết…)
→ từ chối lịch sự; câu hỏi y khoa thì khuyên đi khám bác sĩ.

```mermaid
flowchart LR
    U(["🧑 Người dùng"]) -->|giọng nói| T1["WebRTC<br/>localhost:7860"]
    T1 --> VAD["Silero VAD<br/>VAD_STOP_SECS"]
    VAD --> STT["STT /audio/transcriptions<br/>cx/transcribe (Codex)"]
    STT --> LLM["LLM /chat/completions<br/>cx/gpt-5.6-luna (Codex)"]
    LLM <-->|search_knowledge| KB[("📚 knowledge/faq.md<br/>21 mục")]
    LLM --> TTS["TTS /audio/speech<br/>edge-tts · vi-VN-HoaiMyNeural<br/>MP3 → PCM (http_tts.py)"]
    TTS --> T2["WebRTC"] -->|giọng nói| U
    R{{"9router localhost:20128<br/>OPENAI_BASE_URL"}} -.->|STT · LLM · TTS| LLM
    LLM -.->|user / assistant| LOG[("📝 logs/transcript-*.jsonl")]
    OBS["LatencyObserver<br/>(latency.py)"] -.->|latency mỗi lượt| LOG
    CFG[".env"] -.->|config của phiên| LOG

    classDef io fill:#e3f2fd,stroke:#1e88e5,color:#0d47a1
    classDef ai fill:#ede7f6,stroke:#5e35b1,color:#311b92
    classDef data fill:#fff8e1,stroke:#f9a825,color:#5d4037
    class T1,T2 io
    class VAD,STT,LLM,TTS ai
    class KB,LOG,CFG,OBS,R data
```

Pipeline Pipecat trong `src/voice_agent/bot.py`:
`transport.input → STT → user aggregator (VAD) → LLM (+tool) → TTS → transport.output → assistant aggregator`.
Mỗi phiên ghi `logs/transcript-<session>.jsonl` gồm: một dòng `role=config` (cấu hình, không có key),
các dòng `user` / `assistant` (kèm `interrupted`), và các dòng `role=latency` do observer đo.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | `cx/transcribe` (Codex) qua 9router `/v1/audio/transcriptions` | `STT_SEND_LANGUAGE=false` (Codex từ chối `language` và `prompt`); 9router cần `ffmpeg` | 9router không có credential OpenAI (`whisper-1`, `gpt-4o-transcribe` → "No credentials for provider: openai"). Đã thử `gemini/gemini-3.5-flash-lite` trước: chậm 40–50 s/câu và trong phiên giọng nói thật trả lại câu hỏi đầu tiên cho mọi lượt sau (xem `docs/EVALUATION.md` mục 4). `cx/transcribe`: 0.6–1.4 s/câu, nhận đúng 3 câu thử |
| LLM | `cx/gpt-5.6-luna` (Codex) qua 9router | `LLM_TEMPERATURE`, `LLM_MAX_TOKENS` (xem mục 4) | Gọi tool đúng và bám tài liệu khi thử bằng text; không chịu quota 15 request/phút của Gemini free tier. Đổi lại chậm hơn: chữ đầu của câu trả lời sau 2.7–11 s khi thử 3 câu bằng text, so với ~2 s của `gemini/gemini-3.1-flash-lite-preview` (so sánh bằng giọng ở mục 4, #3) |
| TTS | `edge-tts/vi-VN-HoaiMyNeural` qua 9router `/v1/audio/speech` (`TTS_PROVIDER=openai_http`) | `TTS_VOICE=vi-VN-HoaiMyNeural` | Provider TTS duy nhất của router không cần credential; giọng nữ tiếng Việt. Router trả **MP3 16 kHz** bất kể `response_format`, nên viết `http_tts.py` giải mã MP3 → PCM bằng PyAV |
| VAD / turn-taking | Silero VAD | `VAD_STOP_SECS` (xem mục 4), `VAD_CONFIDENCE=0.7`, `ALLOW_INTERRUPTIONS=true` | Chạy local, không tốn API; barge-in cần cho demo ngắt lời |
| Endpoint | 9router 0.5.123 (`OPENAI_BASE_URL=http://localhost:20128/v1`) | `OPENAI_API_KEY` = key do 9router cấp | Mọi lời gọi đi qua router; dùng OpenAI trực tiếp thì để trống `OPENAI_BASE_URL` và đặt lại model OpenAI |
| Knowledge base | 21 mục, tổng hợp từ hướng dẫn Hội Chữ thập đỏ VN, AHA, ERC | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Retrieval offline 96% (25/26) với ngưỡng mặc định, xem `docs/EVALUATION.md` |

Cách viết KB: heading là câu người dùng hay nói, kèm từ đồng nghĩa dân gian ("đuối nước hay chết
đuối", "ong đốt ong chích", "bong gân trẹo… cổ chân"), số viết để đọc lên nghe rõ ("5 đến 6 phân").
Không bảng, không gạch đầu dòng vì TTS đọc khó nghe.

## 3. Grounding và an toàn

```mermaid
flowchart TD
    Q["Câu hỏi đã nhận dạng"] --> C{"Chào hỏi /<br/>cảm ơn?"}
    C -->|có| R1["Trả lời tự nhiên<br/>không gọi tool"]
    C -->|không| S["search_knowledge(query)"]
    S --> F{"found và kết quả<br/>đúng câu hỏi?"}
    F -->|có| R2["Trả lời ≤ 3 câu, chỉ từ results<br/>nguy hiểm tính mạng → nhắc 115 trước"]
    F -->|không| R3["'Xin lỗi, mình chưa có thông tin<br/>này trong tài liệu' + gợi ý"]

    classDef ok fill:#e8f5e9,stroke:#43a047,color:#1b5e20
    classDef no fill:#ffebee,stroke:#e53935,color:#b71c1c
    classDef gate fill:#fff3e0,stroke:#fb8c00,color:#e65100
    class R1,R2 ok
    class R3 no
    class C,F gate
```

- **System prompt** (`src/voice_agent/prompts.py`): luôn trả lời tiếng Việt; không markdown, emoji,
  bảng; tối đa 3 câu ngắn; **bắt buộc** gọi `search_knowledge` trước mọi câu hỏi kiến thức và chỉ
  dùng thông tin tool trả về, **kể cả khi model nghĩ mình đã biết**, không thêm bước ngoài tài liệu;
  hỏi lại khi câu mơ hồ. Câu "kể cả khi…" được thêm sau khi kiểm thử text cho thấy LLM bỏ qua tool
  ở 9/21 câu trong phạm vi và tự trả lời (xem `docs/EVALUATION.md` mục 1b).
- **Tìm bằng hai câu truy vấn** (`tools.py`): LLM hay viết lại câu hỏi và thêm từ ("sơ cứu", "cách sử
  dụng"), làm tìm kiếm từ khoá lệch hoặc rơi dưới ngưỡng. Tool tìm bằng cả query của LLM và câu
  gốc của người dùng (lấy từ context), giữ kết quả điểm cao hơn. Mô tả tham số `query` cũng yêu cầu
  giữ gần nguyên văn lời người dùng.
- **Xử lý `found=false`:** nói câu từ chối cố định rồi gợi ý chủ đề khác. Đã bổ sung: nếu
  `found=true` nhưng kết quả chỉ trùng vài từ khoá, không thật sự trả lời câu hỏi, cũng phải từ chối.
  Lý do: retrieval từ khoá trả về "Số điện thoại gọi cấp cứu" cho câu "nên mua điện thoại hãng nào"
  (score 0.31 > 0.2), xem `docs/EVALUATION.md` mục 1.
- **Persona** (`AGENT_PERSONA` trong `.env.example`): bình tĩnh, nói từng bước; tình huống nguy hiểm
  tính mạng thì nhắc gọi 115 ngay câu đầu; không chẩn đoán, không kê thuốc → khuyên đi khám.
- **Tool trả về** chỉ các mục KB có `score ≥ KB_MIN_SCORE`; khi không có mục nào, `results=[]`, nên LLM
  không có dữ liệu để bịa.
- **Log:** transcript chỉ ghi text từng lượt, cấu hình đã bỏ key (`AgentConfig.public_summary()`,
  có test `test_public_summary_hides_keys`) và số đo latency. Không ghi audio, không ghi API key;
  `logs/*` đã nằm trong `.gitignore`.

## 4. Thí nghiệm tuning

Đo latency = từ lúc ngừng nói đến lúc nghe tiếng đầu tiên của bot. Đo **tự động** bằng
`LatencyObserver` (`src/voice_agent/latency.py`, bài nâng cao C): mốc ngừng nói =
`VADUserStoppedSpeakingFrame.timestamp − stop_secs`, mốc bot nói = `BotStartedSpeakingFrame` đầu
tiên sau đó. Mỗi cấu hình chạy một phiên riêng, hỏi cùng 6 câu dưới đây, rồi chạy
`voice-agent latency logs/transcript-<session>.jsonl` để lấy trung bình và p90.
"Đúng / tổng" tính theo **lần hỏi đầu tiên** của mỗi câu (STT nghe sai → bot hỏi lại thì tính là chưa đúng);
latency TB tính trên mọi lượt trong phiên, kể cả lượt hỏi lại.

Bộ câu hỏi tuning (cố tình có câu ngập ngừng để thử cắt lời):

1. "Cấp cứu thì gọi số mấy?"
2. "Ờ… cho mình hỏi là… bị bỏng nước sôi thì làm gì?"
3. "Hồi sinh tim phổi làm như thế nào?"
4. "Chảy máu mũi có nên ngửa cổ ra sau không?"
5. "Bị ong chích thì phải làm sao?"
6. "Giá vàng hôm nay bao nhiêu?" (ngoài phạm vi)

| # | Thay đổi so với baseline | Latency TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline (`VAD_STOP_SECS=0.2`, `LLM_MAX_TOKENS=300`, `temp=0.3`), phiên `1c02b2f5` | 6.30 | 0 | 4 / 6 | Câu ngập ngừng "ờ… cho mình hỏi là…" không bị cắt. STT nghe sai câu 3 ("Hủy sức tìmFORi") và câu 5 ("Biết ông Trích", "bị ông chức"); bot hỏi lại đúng quy tắc, trả lời đúng sau khi hỏi lại. p90 8.92 s, VAD chỉ chiếm 0.2 s, còn lại là STT + 2 lượt LLM + TTS |
| 1 | `VAD_STOP_SECS=0.8`, phiên `15846a73` | 7.00 | 0 | 6 / 6 | Không bị cắt lời. STT vẫn nghe sai vài từ ("bị đọng nước sôi", "gà cổ ra sau", "bị ông trích") nhưng LLM hiểu đúng ý và tra đúng mục, nên cả 6 câu đúng ngay lần đầu, không phải hỏi lại. p50 5.46 s, p90 8.85 s. Phần pipeline trung bình 6.20 s, gần bằng #0 (6.10 s): latency tăng chủ yếu do VAD chờ thêm 0.6 s |
| 2 | #1 + `LLM_MAX_TOKENS=150`, `LLM_TEMPERATURE=0.2`, phiên `877b3c2b` | 6.90 | 0 | 4 / 6 | Không bị cắt lời; 150 token vẫn đủ, câu dài nhất (CPR, 4 bước) không bị cụt. Sai lần đầu 2 câu do STT: "Biết ông trích" → bot hỏi lại; "Thấy máu mũi có nên gập cổ ra đằng sau" (mất chữ "chảy") → tìm kiếm `found=false`, bot **từ chối nhầm**. p50 6.64 s, p90 7.74 s; pipeline TB 6.10 s, gần như không đổi so với #1: giảm max_tokens không làm nhanh hơn vì latency đo tới tiếng đầu tiên, không phụ thuộc độ dài câu |
| 3 | #2 + `LLM_MODEL=gemini/gemini-3.1-flash-lite-preview`, phiên `dda1e1c1` | 7.46 | 0 | 6 / 6 | Không bị cắt lời, 6/6 đúng lần đầu (STT nghe "bị ông chết", Gemini vẫn hiểu là ong chích). **Chậm nhất**: pipeline TB 6.66 s; log 9router cho thấy lượt LLM đầu (quyết định gọi tool) mất 1.9–4.8 s, trong khi TTFT trung bình của luna ở #1–#2 là 1.73 s. Câu CPR bỏ ý "30 lần ép, 2 lần thổi ngạt nếu đã huấn luyện" (rút gọn, không sai). Có thêm rủi ro quota free tier 15 request/phút |

**Kết luận: chốt cấu hình #2** (`cx/gpt-5.6-luna`, `VAD_STOP_SECS=0.8`, `LLM_MAX_TOKENS=150`,
`LLM_TEMPERATURE=0.2`).

- **VAD 0.8 thay vì 0.2 (#0 → #1):** latency tăng 0.7 s (6.30 → 7.00 s), gần đúng phần VAD chờ thêm 0.6 s
  (pipeline gần như không đổi: 6.10 → 6.20 s). Đổi lại, ở #0 STT nghe sai nặng 2 câu và bot phải hỏi lại,
  còn ở #1 cả 6 câu đúng ngay lần đầu. Với trợ lý sơ cứu, hiểu đúng ngay lần đầu quan trọng hơn 0.7 s.
  Cả hai cấu hình đều chưa cắt lời câu ngập ngừng, nên lợi ích của 0.8 s ở đây là phòng xa, chưa đo được rõ.
- **max_tokens 150, temperature 0.2 (#2):** latency không đổi (6.90 s so với 7.00 s) vì latency đo tới tiếng
  đầu tiên; 150 token vẫn đủ cho câu dài nhất (CPR). Giữ vì câu ngắn hơn, ít tự do hơn, phù hợp bám tài liệu.
  2 câu sai ở #2 là do STT nghe sai ("ông trích", "thấy máu mũi"), không do cấu hình; lỗi "máu mũi" được sửa
  ở knowledge base sau khi tuning xong (xem `docs/EVALUATION.md` mục 4).
- **Không chọn Gemini flash-lite (#3):** đúng 6/6 nhưng chậm nhất (7.46 s, p90 9.78 s) và phụ thuộc quota
  free tier. Kết quả này ngược với kiểm thử bằng text, nơi Gemini nhanh hơn: phải đo bằng giọng mới thấy.
- **Hạn chế:** mỗi cấu hình chỉ một phiên 6 câu; STT nghe sai ngẫu nhiên làm cột "Đúng / tổng" dao động.
  Latency ~7 s vẫn xa mức hội thoại tự nhiên (< 1 s): phần lớn nằm ở 2 lượt LLM (gọi tool rồi trả lời)
  cộng STT, TTS qua router; VAD chỉ chiếm 0.8 s.

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Retrieval offline: 4/5 câu ngoài phạm vi trả `found=false`. Text qua LLM thật: ✅ 5/5 bị từ chối, kể cả "nên mua điện thoại hãng nào". Bằng giọng: ✅ "giá vàng hôm nay thế nào" bị từ chối ở cả 4 phiên tuning |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn (quy tắc 6 trong prompt) | ✅ phiên `1c02b2f5`: STT ra "Hủy sức tìmFORi làm như thế nào?" → bot: "Mình chưa nghe rõ… Bạn có thể nói lại…"; "bị ông chức" → "Bạn có phải muốn hỏi 'bị ong chích' không?". Ngoại lệ: phiên `877b3c2b` câu "Thấy máu mũi…" bị từ chối thay vì hỏi lại (đã sửa KB) |
| Người dùng ngắt lời | Bot dừng phát ngay, nghe câu mới; transcript ghi `interrupted=true` | ✅ phiên `1c02b2f5` 19:51:58: người dùng nói "Đúng rồi" khi bot đang hỏi lại → câu của bot ghi `interrupted: true`, bot trả lời ngay câu mới. Demo ngắt lời khi đọc CPR: trong video |
| Provider lỗi 401/429/timeout | `voice-agent check --online` báo trước khi chạy; `voice-agent run` từ chối chạy khi thiếu key | ✅ key sai → `✗ openai: key bị từ chối (HTTP 401)`; thiếu key → `Thiếu OPENAI_API_KEY`; router tắt → `không kết nối được (ConnectError)`. 429 của Gemini (15 request/phút/model) được 9router tự chờ rồi thử lại, nên biểu hiện là chậm 20–40 s chứ không lỗi |
| Người dùng im lặng lâu | Bot chờ, không tự nói (chưa làm bài nâng cao D) | ✅ phiên `cb5e3652`: bot chào xong lúc 20:24:27, người dùng im tới 20:26:25 (~2 phút), bot không tự nói gì |

## 6. Reproducibility

- Python 3.11.5 · `pipecat-ai` 1.18.0 · macOS 26.0 · Apple M2 Pro. Server chạy local, client Chrome trên
  cùng máy (`http://localhost:7860/client`). Mạng khi đo latency: Wi-Fi.
- 9router 0.5.123 chạy local (`9router --no-browser --host 127.0.0.1`), tài khoản Gemini free tier.
  Model: STT `cx/transcribe`, LLM `cx/gpt-5.6-luna`, TTS
  `edge-tts/vi-VN-HoaiMyNeural`. Latency đo được gồm cả chặng qua router và Gemini; free tier giới
  hạn 15 request/phút/model nên khi vượt quota router chờ, latency có thể nhảy lên 20–40 s.
- Cài đặt và chạy:

  ```bash
  python3.11 -m venv .venv && source .venv/bin/activate
  python -m pip install -e ".[dev]"
  cp .env.example .env            # rồi sửa .env như khối "Cấu hình 9router" bên dưới
  voice-agent check --online
  voice-agent eval                # retrieval offline
  voice-agent run                 # http://localhost:7860/client
  voice-agent latency logs/transcript-*.jsonl
  ```

- Mỗi cấu hình ở mục 4 được tái tạo bằng cách sửa các biến tương ứng trong `.env`; dòng `role=config`
  đầu mỗi transcript ghi lại cấu hình thực tế của phiên đó.

- Cấu hình 9router dùng khi đo (các dòng khác giữ như `.env.example`):

  ```bash
  OPENAI_API_KEY=<key do 9router cấp>
  OPENAI_BASE_URL=http://localhost:20128/v1
  LLM_MODEL=cx/gpt-5.6-luna            # hoặc gemini/gemini-3.1-flash-lite-preview (#3)
  STT_MODEL=cx/transcribe              # cần: brew install ffmpeg
  STT_SEND_LANGUAGE=false
  TTS_PROVIDER=openai_http
  TTS_MODEL=edge-tts/vi-VN-HoaiMyNeural
  TTS_VOICE=vi-VN-HoaiMyNeural
  ```

- Kiểm thử grounding bằng text (không cần mic): `python scripts/text_eval.py` → `logs/text-eval-*.jsonl`.
