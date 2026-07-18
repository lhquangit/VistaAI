# Legal corpus pipeline

## Mục tiêu

Pipeline đọc toàn bộ Markdown trong `data/nha_nuoc`, phân loại văn bản, tạo đơn
vị pháp lý/phiên bản và áp dụng tuần tự các văn bản sửa đổi theo ngày hiệu lực.

Cây pháp lý chỉ có đúng bốn cấp:
`THONG_TU → DIEU → KHOAN → DIEM`. Chunk thao tác là artifact xử lý, không phải
một cấp trong cây và không được tạo node con dưới Điểm.

## Luồng xử lý

1. **Phân loại**
   - Chỉ dùng title/preamble trước Điều đầu tiên để tránh keyword “sửa đổi” trong
     nội dung hoặc căn cứ pháp lý gây false positive.
   - `ORIGINAL`: thông tư mới, là nguồn seed version.
   - `AMENDMENT`: thông tư sửa đổi/bổ sung/bãi bỏ/ngưng hiệu lực.
   - `CONSOLIDATED`: văn bản hợp nhất, chỉ dùng đối soát.
2. **Thông tư mới**
   - Tách cây `THONG_TU → DIEU → KHOAN → DIEM`.
   - Mã đơn vị: `<MÃ_THÔNG_TƯ>-D<Điều>[-K<Khoản>][-<ĐIỂM>]`.
   - Seed version 1 với `change_type=ORIGINAL`.
3. **Thông tư sửa đổi**
   - Markdown heading tạo khung Điều của chính thông tư sửa đổi.
   - Mỗi Điều được gửi riêng qua `StructuredModelHub`; các Điều chạy song song.
   - LLM trả danh sách chunk thao tác; mỗi chunk gồm Khoản/Điểm nguồn, span nguyên văn,
     dòng context và target context kế thừa.
   - Request có document envelope từ title/tên thông tư, preamble và dẫn chiếu
     trong chính Điều; target code ngoài envelope bị reject.
   - Không dùng regex để quyết định `1.`, `2.` là thao tác nguồn. LLM phải phân biệt
     source với target citation và số trong quoted replacement.
   - Code kiểm tra key nguồn, coverage và overlap rồi tự cắt nguyên văn. Output
     sai fallback nguyên Điều và ghi warning.
   - Mỗi chunk thao tác được gửi riêng cho agent. Chunk có định danh xử lý như
     `chunk:TT6-2023-D1:001`, nhưng chỉ liên kết tới Điều `TT6-2023-D1`; nó
     không được thêm vào cây pháp lý.
   - Nhiều action được phép dùng chung một span nguồn. Model phải trả cùng
     `shared_span_group` và đích riêng cho từng action. Ví dụ câu “Bãi bỏ Khoản
     8, Điểm b Khoản 9 Điều 1” sinh hai action độc lập, cùng nguyên văn nhưng
     lần lượt trỏ tới `...-D1-K8` và `...-D1-K9-B`.
   - Các thao tác từ chunk được đối chiếu với kết quả đọc toàn Điều. Nếu không
     khớp tuyệt đối, tạo phiên bản theo kết quả cấp Điều an toàn nhưng vẫn lưu
     chunk và dấu vết để rà soát.
   - Agent nhận diện `AMEND`, `ADD`, `REPLACE_TEXT`, `REPEAL`, `SUSPEND`, resolve
     target và gọi lookup current version.
   - Với `AMEND` và `REPLACE_TEXT`, pipeline không dùng phần trích trong thông tư
     sửa đổi để ghi đè. Sau khi resolve, nó lấy toàn bộ phiên bản hiện hành của
     đúng `THONG_TU/DIEU/KHOAN/DIEM`, rồi gửi **nội dung hiện hành đầy đủ + yêu
     cầu sửa đổi + nội dung kèm theo yêu cầu** qua `StructuredModelHub`.
   - Model Hub phải trả toàn bộ nội dung mới của đơn vị đã resolve. Code kiểm tra
     đúng mã đơn vị, nội dung không rỗng, thay đổi đã được áp và độ tin cậy trước
     khi tạo phiên bản. Ví dụ `b(ii)` chỉ là vị trí bên trong `Điểm b`: hệ thống
     đọc toàn bộ Điểm b và trả lại toàn bộ Điểm b sau sửa đổi; không tạo cấp
     `b(ii)` và không ghi đoạn `(ii)` đè lên Điểm b.
   - Nếu action là `ADD` nhưng đơn vị đã tồn tại, Model Hub nhận cả nội dung
     hiện hành và nội dung được yêu cầu bổ sung. Khác nhau thì tạo version mới;
     tương đương thì ghi `NO_CHANGE`, không tạo version thừa.
   - Prompt tạo nội dung luôn ghi rõ loại action, chunk nguồn, vị trí được nhắc
     tới và mã đơn vị thực sự được tạo version để tránh sửa nhầm đích.
   - Một Điều có thể sinh nhiều chunk thao tác. Ví dụ corpus hiện tại:
     `TT6-2023-D1` sinh 64 chunk và `TT12-2024-D1` sinh 17 chunk.
   - Đích được dò theo thứ tự `Điểm → Khoản → Điều → Thông tư`; dấu vết ghi
     từng mã đã thử và mã được chọn. Dẫn chiếu như `b(ii)` chỉ là vị trí trong
     nội dung Điểm b, không tạo cấp thứ năm.
   - Với Điều/Mục được bổ sung nguyên cây, agent bung fragment thành các operation
     có thứ tự cha trước, con sau.
4. **Versioning xác định**
   - Code, không phải LLM, áp operation.
   - Version cũ được đóng bằng `effective_to`; version mới liên kết qua
     `previous_version_id`.
   - Đích thiếu, độ tin cậy thấp hoặc thay cụm từ không duy nhất đều vào
     `REVIEW_REQUIRED`.
5. **Trace**
   - `segmentation-trace.json`: raw structured response theo từng Điều và lỗi
     request/validation, phục vụ audit việc xác định chunk thao tác.
   - `agent-trace.json`: từng Điều, truy vấn nào đã gọi, thao tác được đề xuất.
   - `applications.json`: thao tác nào được áp hoặc cần rà soát và lý do.
   - `content-rewrite-trace.json`: version gốc đã đọc, yêu cầu sửa, nội dung
     kèm theo yêu cầu và toàn bộ nội dung mới do Model Hub trả.
   - `version-store.json`: đơn vị pháp lý, phiên bản và quan hệ sau cùng.

## PostgreSQL persistence

Pipeline lưu vào PostgreSQL/pgvector dùng chung với SAG:

- `clause_documents`: tên bảng tương thích cũ, lưu danh tính văn bản và metadata phân loại.
- `legal_chunks`: toàn bộ chunk nguồn, bao gồm thông tư gốc, Điều sửa đổi và
  văn bản hợp nhất; có cột `embedding vector` để bổ sung embedding.
- `clauses`, `clause_versions`, `clause_relations`: tên bảng tương thích cũ cho đơn vị,
  phiên bản và quan hệ. Giá trị cấp nghiệp vụ chỉ là
  `THONG_TU | DIEU | KHOAN | DIEM`.
- `legal_ingestion_runs`: một bản ghi cho mỗi lần batch.
- `amendment_operations`: một dòng cho mỗi thao tác, có thứ tự, đích đủ
  bốn cấp, resolved key, payload, kết quả và review reason.
- `amendment_resolution_steps`: trace truy vấn từ cấp sâu lên ancestor.

Chạy pipeline và persist vào DB SAG local:

```powershell
cd D:\VAIC\git\clause_layer
D:\VAIC\.venv\Scripts\python.exe -m clause_layer.persist `
  ..\data\nha_nuoc `
  --env-file D:\VAIC\SAG\.env `
  --llm-env-file D:\VAIC\VistaAI\.env `
  --host 127.0.0.1 `
  --port 55432 `
  --output ..\reports\legal-pipeline
```

Mật khẩu được đọc trong process từ `.env`, không được ghi vào report/log.
Thêm `--dry-run` để chạy Model Hub và ghi report/trace nhưng không thay đổi DB.
Thêm `--llm-replay <segmentation-trace.json>` để tái dùng kết quả chia chunk.
Có thể dùng đồng thời `--llm-replay` và `--llm-env-file`: chia chunk được replay,
còn bước tạo toàn bộ nội dung phiên bản mới vẫn gọi Model Hub.

## Chạy

Từ thư mục `git/clause_layer`:

```powershell
D:\VAIC\.venv\Scripts\python.exe -m clause_layer.pipeline `
  ..\data\nha_nuoc `
  --output ..\reports\legal-pipeline
```

## Model hub

`LLMAmendmentSegmenter` bắt buộc đi qua
`StructuredModelHub.complete_json(...)`; extractor không gọi trực tiếp SDK/model
provider. `KeywordAmendmentAgent` hiện là phương án dự phòng xác định để trích
thao tác và chạy CI; agent chỉ đề xuất thao tác, không được ghi kho phiên bản.

## Review bắt buộc

Pipeline dùng Model Hub để sửa nội dung bên trong Điểm khi dẫn chiếu như `b(ii)`,
nhưng vẫn buộc rà soát nếu Model Hub không trả được toàn bộ Điểm b hợp lệ. Một
`ADD` trỏ vào đơn vị đã tồn tại, hoặc lệnh bãi bỏ bị ghép sai nhiều đối tượng,
vẫn bị chặn để không làm sai lịch sử phiên bản.
