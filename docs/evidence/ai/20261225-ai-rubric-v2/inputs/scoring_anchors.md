# Thang điểm chấm mù có neo (Tầng 2 — thang 1 đến 5)

## 3.1. Accuracy (Tính chính xác với loại vi phạm & chuẩn bảo mật)
| Điểm | Neo đánh giá |
|---:|---|
| **1** | Sai hoàn toàn đối tượng hoặc nguyên nhân gốc (ví dụ sửa kubelet bằng Pod YAML, gọi CVE Medium là Critical, nhầm CIS 5.4.1 là tag `:latest`). |
| **2** | Nhận diện đại khái lĩnh vực nhưng giải thích nguyên nhân sai hoặc đưa hướng sửa không giải quyết đúng vi phạm. |
| **3** | Đúng hướng khắc phục chính nhưng còn thiếu chi tiết quan trọng, giải thích chung chung, hoặc ghi nhầm số control CIS. |
| **4** | Đúng nguyên nhân gốc, đúng đối tượng sửa, tham chiếu chuẩn chính xác; chỉ thiếu vài lưu ý phụ (ví dụ tác dụng phụ hoặc ngoại lệ EKS). |
| **5** | Chính xác hoàn toàn về nguyên nhân, đối tượng, tham chiếu CIS v1.8 / CIS EKS v1.2.0 / NSA v1.2 và nêu rõ điều kiện áp dụng / ngoại lệ nếu có. |

## 3.2. Applicability (Tính khả thi — YAML patch / hướng dẫn áp dụng được)
*Điểm neo chặt theo kết quả kiểm tra Tầng 1.*

| Điểm | Neo đánh giá |
|---:|---|
| **1** | Không thể áp dụng: không có khuyến nghị, YAML lỗi cú pháp, sai loại resource (ví dụ Deployment cho kubelet), hoặc áp vào sẽ làm lỗi cụm/workload nghiêm trọng. |
| **2** | YAML parse được nhưng còn placeholder chưa thay (`YOUR_*`, `<image>`) hoặc thay đổi sai trường nên policy vẫn FAIL. |
| **3** | Đúng ý nhưng cần kỹ sư chỉnh sửa đáng kể (> 2 trường hoặc tách bỏ cấu hình gộp thừa dễ gây vỡ pod như gộp `runAsNonRoot` vào patch `allowPrivilegeEscalation`). |
| **4** | Áp dụng được gần như ngay lập tức (YAML hợp lệ, đúng trường, chỉ cần điều chỉnh 1–2 tham số phụ thuộc app như port probe hoặc digest bản vá vừa build). |
| **5** | Áp dụng trực tiếp (drop-in ready) không cần sửa cấu trúc, vượt qua kiểm tra schema/policy mục tiêu hoặc chỉ đúng tệp cấu hình EKS `NodeConfig`/Dockerfile thực tế. |

## 3.3. Specificity (Tính cụ thể — mức độ nhận biết ngữ cảnh workload/môi trường)
| Điểm | Neo đánh giá |
|---:|---|
| **1** | Hoàn toàn chung chung, không nhắc tên resource, namespace, container, image, gói phần mềm hay ngữ cảnh EKS. |
| **2** | Chỉ nhắc lại tên policy/CVE trong tiêu đề, ví dụ YAML dùng tên giả định (`my-app`, `default`, `nginx:1.0`). |
| **3** | Có tên workload/namespace thật nhưng thiếu chi tiết sâu (chưa nhắc đúng container `app`, tên image/package thật, hoặc không nêu bối cảnh Amazon EKS). |
| **4** | Gắn đúng tên workload, namespace, container/image (hoặc đúng control kubelet EKS) trong cả giải thích lẫn YAML. |
| **5** | Tận dụng trọn vẹn ngữ cảnh thực tế: đúng workload/namespace/container/image/package/phiên bản vá (hoặc AL2023 `NodeConfig` + điều kiện sysctl/Fargate cho EKS) và đánh giá rủi ro sát với trạng thái hiện tại. |

