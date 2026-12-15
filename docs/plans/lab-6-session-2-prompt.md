# Prompt buổi 6, phần 2 — nhánh AI và lab EKS (lập 2026-12-15)

Cách dùng: mở đoạn chat mới trong thư mục repo, dán khối này:

```text
Bắt đầu buổi 6 phần 2. Đọc docs/plans/lab-6-session-2-prompt.md và làm theo.
Làm mục "Nắm context" trước, tóm tắt 5–8 dòng, rồi hỏi tôi mục "Quyết định cần hỏi".
Chưa sửa code, chưa tạo hay đổi tài nguyên AWS trước khi tôi trả lời.
Gemini key: <đã thêm vào scripts/secrets.env / chưa có>
```

## Người dùng chuẩn bị
- Gemini API key: ghi `GEMINI_API_KEY=<key>` vào `scripts/secrets.env` (git ignore). Không dán key vào chat. Ngày 2026-12-15 file này chưa có.
- Cần key từ chặng 3 trở đi. Chặng 1 và 2 không cần.
- Trước lab: trong WSL chạy `bash scripts/ssm-put-secrets.sh` để đưa key vào SSM.

---

## Trạng thái khi kết thúc phần 1 (2026-12-15)
- `main` có PR #22 (dọn dẹp luồng D) và PR #23 (suy mức CVE từ CVSS). Không còn PR hay branch nào đang mở.
- AWS chỉ còn lớp nền: 8 repo ECR, bucket state, 1 OIDC provider, 6 tham số SSM. Không có cluster.
- Điểm đo trên cluster gần nhất (lab 2026-12-10): A 31.15, B 100, C 40.64.
- Sau PR #23, điểm **dự kiến** là A 17.31, B 100, C 40.64. `score` dùng để tính lấy từ Trivy trong CI, **chưa ai thấy trường này trong VulnerabilityReport trên cluster**.
- Luồng A (nhánh AI, audit 5.4) chưa bắt đầu.

## Nắm context (theo thứ tự)
1. `CLAUDE.md`.
2. `docs/plans/lab-6-session-prompt.md`: "Quyết định đã chốt", "Luồng A", "Lab EKS", "Tài liệu", "Quy tắc", "Báo lại cuối buổi", "Bài học môi trường". Các phần đó **vẫn giữ hiệu lực**; file này chỉ bổ sung và thay những chỗ ghi rõ.
3. `context/2026-12-15_trivy-cvss-severity-fallback.md` và mục 2026-12-15 cuối `context/2026-11-15_testable-rebuild-progress.md`.
4. Audit mục 5.4 (chỉ đọc).
5. Code, dùng `graphify query` trước: `compliance-engine/app/recommender/`, `app/api/routes/{recommendations,ai_analysis,health}.py`, `app/models/{recommendation,finding,ai_summary}.py`, `app/cache*`, `app/main.py`.
6. `git status`, `gh pr list`, `gh run list --limit 5`.

## Quyết định cần hỏi đầu buổi
- **K1. Ai chấm rubric?** Khuyến nghị: người dùng chấm tay, script chỉ sinh bảng có ẩn nguồn rule/AI. Nếu để một LLM chấm thì phải ghi rõ là giới hạn của thực nghiệm.
- **K2. Quy mô thực nghiệm:** số finding mẫu × chiến lược (`basic`, `context_enriched`) × số lần lặp. Trình bày số lần gọi và chi phí ước tính để người dùng chọn.

## Hiện trạng recommender (đo 2026-12-15)
Chạy `RuleBasedRecommender` trên mọi finding FAIL trong `docs/evidence/aws/20261210T062126Z-smoke/`:

| Finding FAIL | Rule khớp | Đánh giá |
|---|---|---|
| 7 policy Kyverno (`drop-all-capabilities`, `run-as-non-root`, `disallow-latest-tag`, `require-labels`, `read-only-rootfs`, `resource-limits`, `require-probes`) | Đúng rule | Template vẫn còn placeholder |
| `TRV-IMG-CRITICAL`, `TRV-IMG-HIGH`, `TRV-IMG-MEDIUM` | Đều SC-002 "Critical CVE", template `disallow-latest-tag.yaml` | **Sai:** High và Medium cũng bị gọi là Critical; cách sửa đúng là nâng image lên bản đã vá |
| `CIS-3.2.1` (anonymous auth của **kubelet**) | CS-001 "API server…", template `security-context-full.yaml` | **Sai** đối tượng và template |
| `CIS-3.2.2`, `CIS-3.2.6` | Không có | **Thiếu** |

- Khớp theo keyword dễ bắt nhầm; nên khớp chính xác theo tên policy, mức của check Trivy và số CIS.
- Đạt ≥ 20 rule mà không thêm rule thừa: 8 policy Kyverno + 3 check Trivy + các check kube-bench mà cluster thật sự chạy. Lab gần nhất có 16 check kube-bench (`findings-kube-bench.json`).
- Lỗi kubelet không sửa bằng YAML của workload. Rule phải chỉ đúng chỗ sửa (cấu hình node group/kubelet của EKS) và nói rõ khi nào không áp dụng được.

Điểm khác cần biết:
- `Finding.raw_metadata` không được lưu vào DB và API không trả về, nên chưa xem được `severity_source` hay render template theo workload.
- **Repo không dùng Alembic.** Schema tạo bằng `Base.metadata.create_all` (`app/main.py`), vốn không thêm cột vào bảng đã có. Lab dùng DB mới nên không sao; DB local cũ phải tạo lại. Ghi rõ điều này trong README.
- `RecommendationRecord` đã có bảng nhưng chưa route nào ghi, và thiếu cột token, chi phí.
- AI summary và remediation plan cache bằng key `…:latest`. AI recommendation cache theo `finding_id` + strategy: kiểm xem có trả kết quả cũ khi dữ liệu của finding đổi không.
- `health.py` gọi `ai_rec.health_check()`, hàm này gọi `generate_content` thật.
- Model mặc định là `gemini-2.5-flash` (`app/config.py`). Trước chặng 3, kiểm tài liệu Google xem model này còn phục vụ không và giá hiện tại.

## Trình tự (mỗi chặng là một điểm dừng được)
### Chặng 1 — PR `feat/ai-rules`
1. Sửa comment trong `tests/test_scorer/test_real_abc.py`: `score` của A lấy từ Trivy CI, không phải từ VulnerabilityReport; `score` 6.5 của C là giá trị giả định.
2. Lưu `raw_metadata` vào DB; trả phần cần thiết qua API (ít nhất `severity_source`). Nếu đổi contract thì sửa plugin và chạy `contract-check`.
3. Rule và template theo bảng trên; render bằng tên resource, container, image, namespace thật.
4. Test: mọi finding FAIL trong evidence phải khớp đúng rule; template render ra không còn placeholder; YAML của A và C hợp lệ.

### Chặng 2 — PR `feat/ai-recommender`
1. Ghi `RecommendationRecord` cho cả rule và AI: latency, model, token vào/ra, chi phí, `scan_id`, lỗi nếu có. Xuất được CSV.
2. Cache theo `scan_id`; health không gọi generation.
3. Rubric `docs/experiments/ai-rubric.md`, bộ mẫu từ evidence thật, script chạy được với Gemini giả lập trong test.

### Chặng 3 — chạy rubric với Gemini thật (không cần AWS)
Chỉ chạy khi người dùng đã thêm key và duyệt số lần gọi ở K2. Sửa lỗi prompt và định dạng trả về ở đây, trước khi dựng cluster.

### Chặng 4 — lab EKS
- Theo mục "Lab EKS" của `lab-6-session-prompt.md`.
- Ngay trước lab, chạy lại workflow `ci-workload-b` nếu image B đã cũ, vì CVE mới có thể làm B tụt điểm.
- Kiểm đầu tiên sau khi có VulnerabilityReport: trường `score` của A có trên cluster thật không. Nếu không có thì A vẫn là 31.15; báo người dùng, không tự đổi công thức.
- Vòng khắc phục làm đổi manifest của A. **Sau khi đo xong phải trả A về bản gốc**, để A vẫn là mẫu kém cho các lab sau.
- Cập nhật bảng điểm trong `compliance-engine/README.md` bằng số đo thật.

Nếu chat gần đầy sau chặng 2 hoặc 3, dừng ở đó, ghi nhật ký và viết prompt cho phần còn lại. **Không bắt đầu lab khi không chắc làm được tới `aws-down`.**

## Quy tắc bổ sung
- Hỏi trước mỗi lần merge và trước mọi lệnh tạo, đổi hay huỷ tài nguyên AWS.
- Chỉ một agent sửa repo tại một thời điểm.
- Số dự kiến và số đo trên cluster phải ghi tách nhau trong mọi tài liệu.
- Commit chỉ sửa `.md` trong `compliance-engine/` vẫn kích hoạt build image; thêm `[skip ci]` nếu không cần, và tự chạy `scripts/check-placeholders.sh` trước.

## Sau buổi 6
Buổi 7: GitHub OAuth (#25) và Golden Path (#27). Việc chuẩn bị, quyết định Q3/Q4/Q6 và DoD nằm ở mục "Chuyển sang buổi 7" của `lab-6-session-prompt.md`.
