-- Thuc hien trong SSMS bang tai khoan quan tri sau khi chay 01_TAO_CSDL.sql.
-- Mat khau lab: LabUser@2026 - chi dung tren may ca nhan.
USE master;
GO
IF NOT EXISTS (SELECT 1 FROM sys.sql_logins WHERE name = N'lab5_user')
    CREATE LOGIN lab5_user WITH PASSWORD = 'LabUser@2026';
GO
USE LAB5_HamBam;
GO
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'lab5_user')
    CREATE USER lab5_user FOR LOGIN lab5_user;
GO
GRANT SELECT, INSERT ON OBJECT::dbo.HashHistory TO lab5_user;
GRANT SELECT, INSERT ON OBJECT::dbo.PasswordUsers TO lab5_user;
GRANT SELECT, INSERT ON OBJECT::dbo.CertificateHistory TO lab5_user;
GO
