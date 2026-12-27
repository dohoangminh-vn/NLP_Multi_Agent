/* Structured Help Center & Contextual Quick Help Drawer Content */
import { copyText, escapeHtml } from './api.js';

export const GUIDE_SECTIONS = [
  {
    id: 'dashboard',
    title: '1. Bắt đầu với Tổng quan AI-First',
    purpose: 'Khởi tạo nhanh kế hoạch bài dạy từ câu mô tả tự nhiên và theo dõi các tác vụ AI gần đây.',
    steps: [
      'Gõ yêu cầu vào ô Trợ lý thiết kế ở đầu trang hoặc chọn 1 chip gợi ý nhanh.',
      'Hệ thống tự nhận diện số bài học, chế độ tiết (45p/90p) và hồ sơ lớp phù hợp rồi chuyển sang màn Soạn giáo án.',
      'Xem 4 thẻ KPI thực tế được tổng hợp trực tiếp từ lịch sử SQLite (không dùng số liệu giả).',
    ],
    example: 'Soạn Bài 20 vòng lặp for 45 phút cho lớp 10A3 cần tăng hỗ trợ',
    output: 'Mở sẵn màn Soạn giáo án với Bài 20, 45p Lý thuyết và tỉ lệ lớp 55/35/10.',
    tips: 'Nút ? trên thanh tiêu đề luôn mở hướng dẫn đúng với màn hình bạn đang xem.',
  },
  {
    id: 'planner',
    title: '2. Soạn giáo án & Hoạt động phân hóa',
    purpose: 'Vận hành LangGraph Multi-Agent Workflow (7 Node): Multimodal Retriever → Class & Bloom Profiler → Outline Planner → HITL Review → Detail & Activity Designer → Classroom Persona Simulator (3 Student Personas) → Neuro-Symbolic Critic.',
    steps: [
      'Chọn nguồn SGK Tin học 10 (Bài 16–29) hoặc PDF tải lên.',
      'Chọn Hồ sơ lớp học có sẵn hoặc kéo 3 thanh trượt Cơ bản / Đạt chuẩn / Nâng cao (tổng tự cân bằng 100%).',
      'Giữ bật HITL để trực tiếp sửa tên hoạt động, thời lượng và bậc Bloom trước khi soạn chi tiết.',
      'Mở Tab "Phân tích Bloom & YCCĐ" để xem biểu đồ Mục tiêu vs Thực tế, 4 chỉ số Bloom và nhận xét từ 3 Student Personas.',
      'Dùng công tắc "Xem trước góc nhìn học sinh" trong từng Phiếu học tập để kiểm tra bản phát cho HS.',
    ],
    example: 'Bài 20 · 45p Thực hành · Tỉ lệ 55/35/10 · Bật HITL & Mô phỏng',
    output: 'Kế hoạch bài dạy chuẩn 4 hoạt động × 4 bước, 3 phiếu phân hóa kèm rubric, kiểm định AST/Sandbox và file Word (.docx).',
    tips: 'Nếu chưa cấu hình API key, hệ thống tự chạy chế độ Offline Mode (Deterministic, $0 API cost).',
  },
  {
    id: 'history',
    title: '3. Quản lý Lịch sử & Phiên bản (v1, v2)',
    purpose: 'Lưu trữ độc lập mọi kế hoạch bài dạy, hỗ trợ lọc/tìm kiếm và theo dõi phiên bản khi soạn lại cùng bài & cùng lớp.',
    steps: [
      'Dùng ô tìm kiếm hoặc bộ lọc Bài học / Trạng thái / Ngày tạo để tra cứu nhanh.',
      'Khi soạn lại một bài đã tồn tại cùng lớp & chế độ, hệ thống mở hộp thoại hỏi tạo phiên bản mới (v2, v3…).',
      'Bấm "Mở xem" để xem lại trọn bộ phân tích Bloom hoặc "DOCX" để tải trực tiếp file Word.',
    ],
    example: 'Lọc Trạng thái = "Đạt kiểm định" → Bấm DOCX để tải về in ấn.',
    output: 'Danh sách phiên bản rõ ràng, xóa có bước xác nhận an toàn.',
    tips: 'Nếu mới chạy xong bài, nhấn "Làm mới" để đồng bộ ngay.',
  },
  {
    id: 'materials',
    title: '4. Kho học liệu & Xử lý PDF đa phương thức',
    purpose: 'Kiểm tra minh bạch nội dung trích xuất từ SGK/SBT và nạp thêm PDF đề cương hoặc bài học ngoài Chủ đề F.',
    steps: [
      'Kéo thả file PDF vào khung tải lên, đặt tiêu đề và chọn chế độ Tổng quát (không ép code Python) hoặc Lập trình.',
      'Hệ thống tự đo tỷ lệ lỗi mã font (mojibake), cắt văn bản theo đoạn/bảng, tách hình ảnh (≥ 120×80px) và tạo BM25 Index.',
      'Dùng PDF & SGK Inspector phía dưới để xem trực tiếp đoạn văn bản, ảnh sơ đồ, YCCĐ và tập cú pháp AST mở khóa của từng bài.',
    ],
    example: 'Tải đề cương Chủ đề A (.pdf) với chế độ "Tổng quát".',
    output: 'Hiển thị số trang, số đoạn text, số hình đã tách và nút "Soạn bài" ngay bên cạnh.',
    tips: 'Bản PDF in thử cũ bị lỗi mã font tiếng Việt sẽ được cảnh báo vàng tự động để tránh RAG Hallucination.',
  },
  {
    id: 'profiles',
    title: '5. Hồ sơ lớp học phân hóa',
    purpose: 'Lưu bộ nhớ (Memory) về cơ cấu năng lực và điều kiện phòng máy của từng lớp để tái sử dụng nhất quán.',
    steps: [
      'Nhấn "+ Thêm hồ sơ lớp" và nhập tỉ lệ Cơ bản / Đạt chuẩn / Nâng cao (tổng 100%).',
      'Xem trước ngay biểu đồ phân bố 6 bậc Bloom mục tiêu tương ứng với hồ sơ lớp đó.',
      'Nhấn "Dùng soạn bài" trên thẻ lớp để chuyển thẳng sang Soạn giáo án.',
    ],
    example: 'Lớp 10A3: 55% Cơ bản / 35% Đạt chuẩn / 10% Nâng cao · 2 HS/1 máy',
    output: 'Hệ thống tăng thời lượng Hình thành kiến thức, bổ sung bảng trace và nghiêng phân bố Bloom về Nhớ/Hiểu/Vận dụng.',
    tips: 'Đặt 1 lớp làm "Mặc định" để tự điền sẵn mỗi khi mở màn Soạn giáo án.',
  },
  {
    id: 'chat',
    title: '6. Trợ lý AI & Câu lệnh nhanh',
    purpose: 'Hỏi đáp học liệu có trích dẫn, điều chỉnh thời lượng giáo án và sinh thêm câu hỏi kiểm tra kèm rubric.',
    steps: [
      'Gõ tự nhiên hoặc dùng lệnh: /hoidap, /giaithich, /suagiaoan, /sinhbaitap, /tracnghiem.',
      'Bật "Mở rộng Bài 16–29" khi cần đối chiếu kiến thức nhiều bài.',
      'Quan sát nhãn Offline Mode vs LLM Online ở góc phải để biết nguồn sinh câu trả lời.',
    ],
    example: '/suagiaoan tăng Luyện tập lên 20 phút',
    output: 'Tự cân bằng tổng phút đúng 45/90, chạy kiểm định AST/Sandbox/Bloom và lưu lại bản cập nhật.',
    tips: 'Khi sửa vượt giới hạn (vd tổng phút không hợp lệ), hệ thống giữ nguyên bản cũ và báo rõ lý do.',
  },
];

export function renderGuide(container) {
  container.innerHTML = `
    <div class="hero-header">
      <h2 class="t-page">Trung tâm hướng dẫn sử dụng</h2>
      <p class="t-body" style="color:var(--text-2)">Hướng dẫn chi tiết từng bước cho giáo viên khai thác hiệu quả hệ thống Multi-Agent thiết kế bài dạy phân hóa.</p>
    </div>
    <div class="grid-2">
      ${GUIDE_SECTIONS.map((g) => `
        <article class="card" style="display:flex;flex-direction:column;gap:10px">
          <h3 class="t-section" style="color:var(--primary)">${escapeHtml(g.title)}</h3>
          <p class="t-body" style="color:var(--text-2)"><strong>Mục đích:</strong> ${escapeHtml(g.purpose)}</p>
          <div>
            <strong class="t-label">Các bước thực hiện:</strong>
            <ol style="margin:6px 0 0 18px;padding:0;font-size:13.5px;display:flex;flex-direction:column;gap:4px">
              ${g.steps.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}
            </ol>
          </div>
          <div class="diff-note" style="margin:4px 0">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
              <strong style="font-size:12.5px">Ví dụ đầu vào:</strong>
              <button type="button" class="btn btn--secondary btn--sm" data-copy-ex="${escapeHtml(g.example)}">Sao chép</button>
            </div>
            <div class="mono" style="margin-top:4px">${escapeHtml(g.example)}</div>
          </div>
          <p class="t-caption"><strong>Kết quả mong đợi:</strong> ${escapeHtml(g.output)}</p>
          <p class="t-caption" style="color:var(--ok)"><strong>Lưu ý:</strong> ${escapeHtml(g.tips)}</p>
        </article>
      `).join('')}
    </div>
  `;
  container.querySelectorAll('[data-copy-ex]').forEach((b) => {
    b.addEventListener('click', () => copyText(b.getAttribute('data-copy-ex'), 'Đã sao chép ví dụ'));
  });
}

export function getQuickHelpHtml(route) {
  if (route === 'guide') {
    return `
      <div style="display:flex;flex-direction:column;gap:12px">
        <h3 class="t-card" style="color:var(--primary)">Mẹo dùng Trung tâm hướng dẫn</h3>
        <p class="t-body" style="color:var(--text-2)">Bạn đang xem toàn bộ 6 mục hướng dẫn chi tiết theo từng màn hình của hệ thống.</p>
        <ul style="margin:0 0 0 18px;padding:0;display:flex;flex-direction:column;gap:6px;font-size:13.5px">
          <li>Nhấn <strong>Sao chép</strong> ở bất kỳ ô ví dụ nào để dán nhanh vào Trợ lý AI hoặc biểu mẫu soạn bài.</li>
          <li>Khi chuyển sang màn hình khác (Tổng quan, Soạn giáo án, Lịch sử…), nút <strong>?</strong> này sẽ tự đổi sang hướng dẫn ngữ cảnh tương ứng.</li>
        </ul>
      </div>
    `;
  }
  const sec = GUIDE_SECTIONS.find((g) => g.id === route) || GUIDE_SECTIONS[0];
  return `
    <div style="display:flex;flex-direction:column;gap:12px">
      <h3 class="t-card" style="color:var(--primary)">${escapeHtml(sec.title)}</h3>
      <p class="t-body" style="color:var(--text-2)">${escapeHtml(sec.purpose)}</p>
      <ol style="margin:0 0 0 18px;padding:0;display:flex;flex-direction:column;gap:6px;font-size:13.5px">
        ${sec.steps.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}
      </ol>
      <div class="diff-note"><strong>Ví dụ:</strong><div class="mono" style="margin-top:4px">${escapeHtml(sec.example)}</div></div>
      <p class="t-caption"><strong>Kết quả:</strong> ${escapeHtml(sec.output)}</p>
      <p class="t-caption" style="color:var(--ok)"><strong>Mẹo:</strong> ${escapeHtml(sec.tips)}</p>
    </div>
  `;
}
