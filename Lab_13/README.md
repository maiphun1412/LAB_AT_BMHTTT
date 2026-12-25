# LAB 13 – Trao đổi khóa Diffie–Hellman và TCP Socket

- **Tên bài thực hành:** Lab 13 (Tài liệu Week 4) – Trao đổi khóa Diffie–Hellman và TCP Socket
- **Mục tiêu:** Triển khai giao thức trao đổi khóa Diffie–Hellman 2048 bit giữa Alice – Bob qua kênh truyền TCP Socket và dẫn xuất khóa đối xứng.
- **Nội dung đã thực hiện:** Xây dựng project Maven LAB4_DHSocket (week_04), cài đặt CryptoUtil (DH 2048 bit, vân tay SHA-256, dẫn xuất DES/AES-GCM), LocalExchange, rm_Alice, rm_Bob, rm_socket_Server / rm_socket_Client và lưu lịch sử SQL Server.
- **Công nghệ/công cụ:** Java 17+, Maven, Java Socket TCP, Java Swing, Microsoft SQL Server.
- **Kết quả đạt được:** Trao đổi khóa bí mật chung và truyền tin mã hóa qua TCP Socket thành công; hoàn thiện báo cáo LAB 4_11CNPM2_1150080146_NguyenThiPhuongMai.docx.
- **Hướng dẫn chạy:** Mở LAB4_DHSocket bằng NetBeans/Maven, chạy Server trước rồi kết nối Client.
