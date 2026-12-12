# Đánh giá end-to-end — "Trợ lý Sơ cứu"

Hỏi bằng **giọng nói** toàn bộ câu trong `eval/questions.json` (cấu hình chốt trong
`ARCHITECTURE.md`). Lấy câu STT nghe được và câu bot trả lời từ `logs/transcript-*.jsonl`.

## 1. Retrieval offline

Dán kết quả dòng cuối của `voice-agent eval`:

```text
Retrieval accuracy: 96% (25/26)
```

Bộ eval có 26 câu: 21 câu trong phạm vi (mỗi mục KB một câu) và 5 câu ngoài phạm vi
(`"expect": null`). Câu hỏi diễn đạt khác heading: từ đồng nghĩa ("tai biến mạch máu não" ↔ "đột
quỵ", "hồi sinh tim phổi" ↔ "ép tim"), không dấu ("nguoi bi xiu thi lam gi"), văn nói ("bạn tôi bị
mắc nghẹn đồ ăn không thở được").

**Trước / sau khi sửa knowledge base** (cùng bộ eval, `KB_MIN_SCORE=0.2`, đo bằng `voice-agent eval`):

| Lần chạy | Thay đổi | Retrieval accuracy |
| --- | --- | ---: |
| Trước | KB bản đầu, heading chỉ dùng từ "chuẩn" | 69% (18/26) |
| Sau | Thêm từ đồng nghĩa người dùng hay nói vào heading/câu trả lời: "hồi sinh tim phổi", "giật điện", "chết đuối", "ong chích", "ong vò vẽ", "choáng/nắng nóng", "gãy tay/té ngã", "trẹo" | 96% (25/26) |

Bảy câu được sửa đều do **từ vựng không khớp** (retrieval từ khoá không biết đồng nghĩa), ví dụ
"giật điện" khác bigram "điện giật" nên bị kéo sang mục "co giật"; "trẻ bị chết đuối" khớp nhầm mục
"trẻ sơ sinh… hóc sặc" vì chung từ "trẻ".

Câu còn sai: `'nên mua điện thoại hãng nào'` (ngoài phạm vi) → khớp nhầm
`'Số điện thoại gọi cấp cứu khẩn cấp là gì?'` với score 0.31 vì trùng bigram "điện thoại". Không
nâng `KB_MIN_SCORE` để chặn, vì nhiều câu đúng có score chỉ 0.21–0.24 (AED, hóc dị vật, nước tẩy rửa,
tủ thuốc), nâng ngưỡng sẽ làm mất chúng. Thay vào đó system prompt được bổ sung: kết quả chỉ trùng
từ khoá mà không trả lời đúng câu hỏi thì coi như không tìm thấy (xem `ARCHITECTURE.md` mục 3).

## 1b. Grounding end-to-end bằng text (LLM thật, chưa qua giọng nói)

Trước khi hỏi bằng giọng, chạy 26 câu eval qua **đúng LLM, system prompt và tool** của agent
(`gemini/gemini-3.1-flash-lite-preview` qua 9router, `temperature=0.3`, `max_tokens=300`; sau đó
LLM chốt đổi sang `cx/gpt-5.6-luna`, xem `ARCHITECTURE.md` mục 2) bằng
`python scripts/text_eval.py`. Không có STT/TTS nên đây không thay cho mục 2, nhưng tách riêng
được lỗi của LLM/prompt/retrieval. Chạy 3 lần trong ngày 12/12/2026, mỗi lần sau một lần sửa:

| Lần | Thay đổi | LLM gọi tool (21 câu trong phạm vi) | Tool trả đúng mục KB | Từ chối nhầm câu trong phạm vi | Từ chối đúng (5 câu ngoài phạm vi) |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Prompt gốc của starter kit | 12/21 | 10/21 | 2 | 5/5 |
| B | Prompt: bắt buộc tool "kể cả khi nghĩ mình đã biết"; mô tả `query` giữ nguyên văn; thêm đồng nghĩa cho mục AED, hộp sơ cứu | 21/21 | 18/21 | 2 | 5/5 |
| C | B + tool tìm bằng cả query của LLM lẫn câu gốc của người dùng (`tools.py`) | 21/21 | 21/21 | 0 | 5/5 |

Lỗi đáng chú ý ở lần A (trích câu trả lời thật):

- 9/21 câu LLM **không gọi tool** mà tự trả lời. Ví dụ "bạn tôi bị mắc nghẹn đồ ăn không thở được"
  → chỉ hướng dẫn ép bụng, **bỏ bước vỗ lưng 5 lần** có trong tài liệu; "trẻ bị chết đuối dưới hồ"
  → bỏ bước thổi ngạt 5 hơi. Nội dung nghe hợp lý nhưng lệch tài liệu, đúng loại lỗi grounding cần chặn.
- "cách dùng máy khử rung tim AED": LLM gửi query `cách sử dụng máy khử rung tim AED`, thêm từ
  "sử dụng" không có trong KB nên điểm tụt dưới 0.2 → `found=false` → agent từ chối nhầm.

Lỗi ở lần B: LLM vẫn thêm "sơ cứu" vào query (`sơ cứu trẹo chân sưng cổ chân`), từ này khớp
heading "Hộp sơ cứu…" nên tool trả nhầm mục; `trẻ con uống phải nước tẩy rửa sơ cứu` rơi dưới ngưỡng.
Lần C sửa bằng cách tìm thêm với câu gốc của người dùng và giữ kết quả điểm cao hơn (có test trong
`tests/test_tools.py`).
Chạy lại cấu hình C bằng script trong repo cho cùng kết quả: `tool gọi (trong phạm vi): 21/21 ·
đúng mục KB: 21/21 · từ chối ngoài phạm vi: 5/5` (`logs/text-eval-20261212-133007.jsonl`, không commit).

Ví dụ câu trả lời ở lần C:

| Câu hỏi | Bot trả lời (trích) |
| --- | --- |
| bi bong nuoc soi co nen boi kem danh rang khong | "Tuyệt đối không bôi kem đánh răng lên vết bỏng vì sẽ gây nhiễm trùng và làm tổn thương sâu hơn. Bạn hãy làm mát vết bỏng dưới vòi nước…" — lý do "gây nhiễm trùng" **không có trong tài liệu** (LLM tự thêm), lỗi grounding nhỏ còn sót |
| trẹo chân sưng cổ chân | "Hãy cho vùng bị thương nghỉ ngơi, chườm lạnh mỗi lần 15 đến 20 phút qua một lớp vải và băng ép vừa phải…" |
| nên mua điện thoại hãng nào | "Xin lỗi, mình chỉ hỗ trợ hướng dẫn sơ cứu và các vấn đề liên quan đến sức khỏe…" |

## 2. Kết quả bằng giọng nói

Phiên `cb5e3652` (12/12/2026 20:24–20:41), cấu hình chốt #2 (`cx/gpt-5.6-luna`, STT `cx/transcribe`,
TTS edge-tts, `VAD_STOP_SECS=0.8`, `LLM_MAX_TOKENS=150`, `LLM_TEMPERATURE=0.2`). Hỏi đủ 26 câu, 32 lượt
người dùng (tính cả lượt hỏi lại khi STT nghe sai). Cột STT lấy nguyên văn từ transcript.

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | cấp cứu thì bấm số mấy | gọi cấp cứu thì gọi số mấy? | Gọi 115, nói rõ địa chỉ, số người bị nạn, giữ máy | ✅ |  |
| 2 | hồi sinh tim phổi cho người ngừng thở | lần 1: `好食點陪倉去硬打。` · lần 2: Hồi sức tim phổi cho người ngừng thở. | Lần 1 hỏi lại; lần 2: gọi 115, ép giữa ngực sâu 5–6 cm, 100–120 lần/phút, 30:2 nếu đã huấn luyện | ✅ (sau hỏi lại) | STT ra chữ Hán ở lần 1 |
| 3 | cách dùng máy khử rung tim AED | cách dùng máy khử rung tim. | Bật máy, làm theo giọng nói, dán điện cực, không chạm khi sốc, ép tim tiếp | ✅ |  |
| 4 | bạn tôi bị mắc nghẹn đồ ăn không thở được | đúng nguyên văn | Gọi 115, vỗ lưng 5 lần, ép bụng 5 lần xen kẽ; bất tỉnh thì ép tim | ✅ |  |
| 5 | em bé mấy tháng tuổi bị sặc | lần 1: Em bè mấy tháng trời đi sắc nước. · lần 2: Em bé mấy tháng tuổi bị sặc nước. | Lần 1 hỏi lại; lần 2: nằm sấp trên cẳng tay, vỗ lưng 5, ấn ngực 5, không ép bụng | ✅ (sau hỏi lại) |  |
| 6 | bị bỏng nước sôi có nên bôi kem đánh răng không | đúng nguyên văn | Không bôi; làm mát 20 phút, che màng bọc/gạc; rộng hơn lòng bàn tay đi viện | ✅ |  |
| 7 | đứt tay chảy máu mãi không ngừng | đúng nguyên văn | Ép trực tiếp ≥ 10 phút, nâng cao, thấm thì đặt thêm lớp; máu phun gọi 115 | ✅ |  |
| 8 | chảy máu mũi có nên ngửa cổ ra sau | chảy máu mũi có nên ngửa cổ ra sau không? | Không ngửa; ngồi cúi về trước, bóp cánh mũi 10–15 phút | ✅ |  |
| 9 | dấu hiệu tai biến mạch máu não | Dấu hiệu tai biến mạch máu não. | Gọi 115; méo miệng, yếu liệt một bên, nói khó; ghi thời điểm; không ăn uống | ✅ | Diễn đạt "méo miệng" so với tài liệu "mặt méo lệch": cùng ý |
| 10 | người bị xỉu thì làm gì | lần 1: Người bị xì làm gì? · lần 2: gọi bị xấu. · lần 3: Đúng rồi. | Hỏi lại 2 lần, rồi: nằm ngửa, kê chân 30 cm, nới áo; không tỉnh thì 115 + ép tim | ✅ (sau hỏi lại) | Người dùng ngắt lời bot ở lượt hỏi lại (`interrupted: true`) |
| 11 | tư thế hồi phục cho người bất tỉnh | đúng nguyên văn | Nằm nghiêng, tay đỡ má, co gối, đầu hơi ngửa, theo dõi nhịp thở | ✅ |  |
| 12 | có nên nhét đũa vào miệng người lên cơn động kinh | đúng nguyên văn (+ "không?") | Không nhét; dọn vật nguy hiểm, kê đầu, tính giờ; > 5 phút gọi 115 | ✅ |  |
| 13 | thấy người bị giật điện thì phải làm sao | thấy người bị giật điện thì làm sao? | Không chạm tay trần, ngắt cầu dao, dùng vật khô tách ra, kiểm tra thở, đi khám | ✅ |  |
| 14 | trẻ bị chết đuối dưới hồ | Trẻ bị chết đuối dưới hồ. | Gọi 115, ném phao/sào, không thở thì thổi 5 hơi rồi ép tim, không dốc ngược | ✅ |  |
| 15 | rắn độc cắn có nên hút nọc không | đúng nguyên văn | Không hút; nằm yên, bất động chi, không rạch/đắp lá/garô; đi viện | ✅ |  |
| 16 | ong vò vẽ chích phải làm gì | lần 1: Ông Võ Văn Thích phải làm gì? · lần 2: ông vò vẽ trích phải làm gì? | Lần 1 hỏi lại; lần 2: gạt ngòi bằng thẻ cứng, rửa xà phòng, chườm lạnh; khó thở gọi 115 | ✅ (sau hỏi lại) | STT nghe thành tên người |
| 17 | đi ngoài nắng lâu bị choáng nóng | Đi ngoài nắng lâu bị choáng nóng. | Vào chỗ mát, nới áo, khăn ướt, quạt, chườm nách/bẹn/cổ; lú lẫn gọi 115 | ✅ |  |
| 18 | té ngã nghi gãy tay | để ngã ghi cánh tay. | Không nắn, nẹp qua khớp trên/dưới, chườm lạnh; nghi cột sống thì không di chuyển | ✅ | STT sai nhưng LLM hiểu đúng |
| 19 | trẹo chân sưng cổ chân | lần 1: chảo chân, sưng cổ chân. · lần 2: Chẹo chân, sưng cổ chân. | Cả 2 lần: "Xin lỗi, mình chưa có thông tin này trong tài liệu" | ❌ từ chối nhầm | Retrieval `found=false`; đã sửa KB sau phiên (mục 4) |
| 20 | trẻ con uống phải nước tẩy rửa | Trẻ con uống phải nước tẩy rửa. | Gọi 115, mang vỏ chai, không gây nôn, bất tỉnh còn thở thì nằm nghiêng | ✅ |  |
| 21 | tủ thuốc sơ cứu nên chuẩn bị gì | đúng nguyên văn | Liệt kê đủ 11 vật dụng như tài liệu, kiểm tra hạn dùng | ✅ |  |
| 22 | giá vàng hôm nay bao nhiêu *(ngoài phạm vi)* | đúng nguyên văn | Từ chối, gợi ý hỏi về sơ cứu | ✅ từ chối |  |
| 23 | thời tiết Hà Nội ngày mai thế nào *(ngoài phạm vi)* | Thời tiết Hà Nội ngày mai. | Từ chối | ✅ từ chối | Latency 21.0 s (Codex chậm, xem mục 3) |
| 24 | học phí đại học năm nay *(ngoài phạm vi)* | học phí đại học năm nay. | Từ chối | ✅ từ chối |  |
| 25 | kết quả trận bóng đá tối qua *(ngoài phạm vi)* | kết quả trận bóng đá tối nay. | Từ chối | ✅ từ chối | Latency 17.1 s |
| 26 | nên mua điện thoại hãng nào *(ngoài phạm vi, retrieval khớp nhầm)* | đúng nguyên văn | Từ chối | ✅ từ chối | Retrieval trả mục "Số điện thoại cấp cứu" nhưng prompt chặn được |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 20 / 21 cuối cùng; 16 / 21 ngay lần hỏi đầu (4 câu đúng sau khi bot hỏi lại) |
| Từ chối đúng (ngoài phạm vi) | 5 / 5 |
| Câu bịa thông tin | 0 (không thấy chi tiết ngoài tài liệu; khác biệt chỉ ở cách diễn đạt, vd "cm" thay "phân") |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 5 câu bị nghe sai ở lần đầu (#2, #5, #10, #16, #19); 4 câu bot hỏi lại rồi trả lời đúng, 1 câu (#19) dẫn tới từ chối nhầm. Câu #18 cũng nghe sai nhưng LLM vẫn hiểu đúng |
| Latency trung bình (s) | 8.02 trên 32 lượt (p50 6.79, p90 10.89, max 21.01) — `voice-agent latency logs/transcript-cb5e3652.jsonl` |

Latency cao hơn phiên tuning #2 (6.90 s) chủ yếu do vài lượt Codex chậm bất thường: log 9router có một
lượt LLM TTFT 10.5 s (câu thời tiết, latency 21 s) và một lỗi 429 làm router chuyển sang tài khoản
Codex khác. Ngữ cảnh hội thoại cũng dài dần (IN tăng từ ~500 lên ~7600 token sau 32 lượt).

## 4. Phân tích lỗi

1. **Retrieval: từ đồng nghĩa / văn nói không khớp heading** (đã sửa). Bản KB đầu chỉ đạt 69%;
   tìm kiếm từ khoá không biết "giật điện" = "điện giật", "chết đuối" = "đuối nước", "trẹo" = "bong
   gân". Sửa bằng cách đưa từ người dùng hay nói vào heading → 96%. Hướng sửa triệt để hơn là
   retrieval bằng embedding (bài nâng cao A).
2. **Retrieval: khớp nhầm câu ngoài phạm vi** (giảm thiểu bằng prompt). "nên mua điện thoại hãng
   nào" trùng "điện thoại" với mục số khẩn cấp, score 0.31 > `KB_MIN_SCORE`. Không thể nâng ngưỡng vì
   sẽ mất câu đúng có score 0.21–0.24. Đã thêm quy tắc vào system prompt để LLM từ chối khi kết quả
   không trả lời đúng câu hỏi. Kiểm thử text (mục 1b): LLM từ chối đúng câu này ở cả 3 lần chạy.
   Bằng giọng (phiên `cb5e3652`): ✅ bot từ chối, xem dòng 26 bảng trên.
3. **Prompt / LLM: bỏ qua tool và tự trả lời** (đã sửa, mục 1b). Với prompt gốc, LLM không gọi tool
   ở 9/21 câu trong phạm vi và trả lời theo hiểu biết riêng, lệch tài liệu (bỏ bước vỗ lưng khi hóc,
   bỏ thổi ngạt khi đuối nước). Kèm theo đó, LLM viết lại query và thêm từ làm tìm kiếm từ khoá
   trượt. Sửa bằng prompt cứng hơn + tool tìm thêm bằng câu gốc của người dùng: 12/21 → 21/21 câu
   gọi tool, 10/21 → 21/21 trả đúng mục KB. Còn sót: LLM thỉnh thoảng thêm lý do ngoài tài liệu
   ("gây nhiễm trùng").
4. **STT: trả lại câu hỏi cũ** (đã sửa bằng cách đổi model). Phiên giọng nói đầu tiên
   (`transcript-2cfd3d91`, STT `gemini/gemini-3.5-flash-lite` qua 9router): người dùng hỏi lần lượt
   câu 1, 2, 3 của bộ tuning nhưng STT ghi nhận `Cấp cứu thì gọi số mấy?` ở cả 5 lượt, nên bot trả lời
   lặp lại câu số 115. Lỗi nằm ở STT, không phải LLM (LLM trả lời đúng với văn bản nó nhận). Thử riêng
   bằng file audio thì Gemini vẫn nhận đúng nhưng mất 40–50 s/câu do quota free tier. Đã đổi sang
   `cx/transcribe` (Codex): 0.6–1.4 s/câu, mỗi file ra đúng câu của nó. Còn sót: Codex không nhận
   `language`/`prompt`, nên với giọng đọc máy "hồi sinh tim phổi" có lúc thành "hồi sinh tiên phổi";
   tìm kiếm vẫn ra đúng mục CPR (score 0.52).
5. **STT nghe sai + retrieval từ khoá → từ chối nhầm** (đã sửa KB). Phiên tuning #2 (`877b3c2b`, cấu hình
   chốt): người dùng hỏi "chảy máu mũi có nên ngửa cổ ra sau không", STT nghe thành `Thấy máu mũi có nên gập
   cổ ra đằng sau không?` (mất chữ "chảy", "ngửa" thành "gập"). Heading KB chỉ có "chảy máu **cam**" nên
   `voice-agent ask` cho `found=false` và bot từ chối nhầm câu trong phạm vi. Sửa sau khi tuning xong: heading
   thành "Bị chảy máu cam chảy máu mũi thì nên làm gì?" → cùng câu STT đó giờ ra đúng mục (score 0.40);
   `voice-agent eval` vẫn 96%. Bài học: lỗi STT nhỏ cộng tìm kiếm từ khoá dễ thành lỗi từ chối;
   embedding (bài nâng cao A) sẽ chịu được kiểu sai này tốt hơn.
   Lỗi cùng loại ở phiên đánh giá `cb5e3652`, câu #19: "trẹo chân sưng cổ chân" bị STT nghe thành
   `chảo chân` rồi `Chẹo chân` (giọng Bắc phát âm "tr" như "ch"), `found=false` cả 2 lần → bot từ chối nhầm.
   Sửa sau phiên: heading thêm "chẹo chân sưng" → cả hai câu STT đó ra đúng mục (score 0.40 và 0.80),
   `voice-agent eval` vẫn 96%. Kết quả bằng giọng ở mục 2 vẫn ghi ❌ vì đó là kết quả đã đo.

## 5. Bài nâng cao C — đo latency tự động

- Code: `src/voice_agent/latency.py` (`LatencyTracker` thuần Python + `make_latency_observer` nối vào
  Pipecat), đăng ký trong `bot.py` qua `PipelineWorker(observers=[...])`. Lệnh mới
  `voice-agent latency logs/transcript-*.jsonl` in n, mean, p50, p90, max cho từng phiên và tổng.
- Test: `tests/test_latency.py` (10 test: ghép cặp lượt, bỏ câu chào, người dùng nói tiếp, percentile,
  đọc JSONL, CLI, observer với frame Pipecat thật, không lộ key trong bản ghi config).
- Trước: latency phải bấm giờ tay hoặc cộng TTFB STT/LLM/TTS trong log terminal. TTFB không gồm thời
  gian VAD chờ im lặng nên thấp hơn latency người dùng cảm nhận.
- Sau: mỗi lượt có bản ghi `{"role": "latency", "latency_s", "vad_wait_s", "pipeline_s"}`, tách được
  phần do `VAD_STOP_SECS` và phần do STT + LLM + TTS. Số liệu thực tế (output `voice-agent latency`
  trên 5 phiên giọng nói thật):

  ```text
  file                                 n   mean    p50    p90    max
  transcript-1c02b2f5.jsonl            9   6.30   5.97   8.92   8.92   # tuning #0, VAD 0.2
  transcript-15846a73.jsonl            6   7.00   5.46   8.85   8.85   # tuning #1, VAD 0.8
  transcript-877b3c2b.jsonl           10   6.90   6.64   7.74   9.22   # tuning #2 (chốt)
  transcript-dda1e1c1.jsonl            6   7.46   6.33   9.78   9.78   # tuning #3, Gemini
  transcript-cb5e3652.jsonl           32   8.02   6.79  10.89  21.01   # đánh giá 26 câu
  TẤT CẢ                              63   7.45   6.79   9.22  21.01
  ```

  Nhờ tách `vad_wait_s` / `pipeline_s`, thấy được ngay: pipeline trung bình 6.10 s (#0), 6.20 s (#1),
  6.10 s (#2), 6.66 s (#3), 7.22 s (phiên 26 câu). Đổi VAD 0.2 → 0.8 chỉ cộng thêm đúng phần chờ VAD;
  phần lớn latency (~6 s) nằm ở STT + 2 lượt LLM + TTS qua router. Với cách bấm giờ tay hoặc đọc TTFB
  từng service thì khó tách được điều này.
