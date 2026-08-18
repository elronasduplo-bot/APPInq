CREATE DATABASE IF NOT EXISTS sistema_inquilinos;

USE sistema_inquilinos;

CREATE TABLE IF NOT EXISTS Inquilino (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nombres VARCHAR(100) NOT NULL,
    apellidos VARCHAR(100) NOT NULL,
    cedula VARCHAR(20) NOT NULL UNIQUE,
    correo VARCHAR(150),
    fecha_ingreso DATE NOT NULL,
    telefono VARCHAR(15),
    ultimo_pago DATE,
    lugar varchar(200)
);

CREATE TABLE IF NOT EXISTS Pagos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    inquilino_id INT NOT NULL,
    fecha_pago DATE, -- cuando pagó realmente
    mes_correspondiente DATE NOT NULL, -- el mes que está pagando
    estado ENUM('pendiente', 'pagado', 'atrasado') DEFAULT 'pendiente',

    FOREIGN KEY (inquilino_id) REFERENCES Inquilino(id) ON DELETE CASCADE
);

CREATE USER 'appuser'@'localhost' IDENTIFIED BY '123456';

GRANT ALL PRIVILEGES ON sistema_inquilinos.* TO 'appuser'@'localhost';

FLUSH PRIVILEGES;