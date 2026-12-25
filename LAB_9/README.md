# LAB 9 – Remote DNS Cache Poisoning trong môi trường pfSense cô lập

- **Tên bài thực hành:** Lab 9 (Lab 10 tài liệu) – Remote DNS Cache Poisoning trong môi trường pfSense cô lập
- **Mục tiêu:** Kiểm chứng kịch bản tấn công đầu độc bộ nhớ đệm DNS từ xa khi attacker không thể nghe lén trực tiếp lưu lượng LAN.
- **Nội dung đã thực hiện:** Thiết lập baseline mạng pfSense, chứng minh attacker không sniff được DNS nội bộ, chạy kịch bản tấn công và phân tích log PENDING/HIT/CACHE.
- **Công nghệ/công cụ:** VMware Workstation, pfSense, DNS Server, Python/Scapy (LAB10/), Wireshark.
- **Kết quả đạt được:** Phân tích được cơ chế phòng vệ/đầu độc từ xa qua log DNS và hoàn thành báo cáo 1150080146_NguyenThiPhuongMai.docx.
