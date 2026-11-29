# Use the pure-Python PyMySQL driver as a drop-in for mysqlclient (no system headers needed).
try:
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)  # satisfy Django's mysqlclient version check
    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover - only relevant when using sqlite
    pass
