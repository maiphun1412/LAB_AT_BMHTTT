-- BAI 3 - TAO SQL LOGIN CHI DUOC INSERT/SELECT LICH SU
-- Thay <THAY_BANG_MAT_KHAU_MANH> bang mat khau manh truoc khi chay tren may ca nhan.
-- SQL Server phai bat SQL Server and Windows Authentication mode (Mixed mode).
USE master;
GO
IF SUSER_ID(N'lab3_user') IS NULL
BEGIN
    CREATE LOGIN lab3_user WITH PASSWORD = '<THAY_BANG_MAT_KHAU_MANH>', CHECK_POLICY = ON;
END;
GO
USE LAB3_MaHoaKhoaCongKhai;
GO
IF DATABASE_PRINCIPAL_ID(N'lab3_user') IS NULL
BEGIN
    CREATE USER lab3_user FOR LOGIN lab3_user;
END;
GO
GRANT SELECT, INSERT ON OBJECT::dbo.History TO lab3_user;
GO
