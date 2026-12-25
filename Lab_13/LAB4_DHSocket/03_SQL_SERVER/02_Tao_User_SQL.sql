-- Bai thuc hanh chi dung tai khoan tren may rieng cua sinh vien.
-- Mat khau lab: LabUser@2026 - chi dung tren may ca nhan.
USE master;
GO
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name=N'lab4_user')
BEGIN
    CREATE LOGIN lab4_user WITH PASSWORD=N'LabUser@2026', CHECK_POLICY=ON;
END;
GO
USE LAB4_DHSocket;
GO
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name=N'lab4_user')
BEGIN
    CREATE USER lab4_user FOR LOGIN lab4_user;
END;
GO
GRANT SELECT, INSERT ON dbo.EventHistory TO lab4_user;
GO
