class DatabaseRouter:
    """
    A router to control all database operations between 
    PostgreSQL (default) and MySQL (external_mysql).
    """

    # List of models that live in the MySQL database
    MYSQL_MODELS = ['valuation', 'unscheduledft', 'vehicleregistry']

    def db_for_read(self, model, **hints):
        """Reads for MySQL models go to external_mysql."""
        if model._meta.model_name in self.MYSQL_MODELS:
            return 'external_mysql'
        return 'default'

    def db_for_write(self, model, **hints):
        """Writes for MySQL models go to external_mysql."""
        if model._meta.model_name in self.MYSQL_MODELS:
            return 'external_mysql'
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        """No cross-database foreign keys (Postgres <-> MySQL)."""
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        Prevents Django from trying to create MySQL tables in Postgres
        and vice versa.
        """
        if model_name in self.MYSQL_MODELS:
            return db == 'external_mysql'
        
        # All other apps (Auth, Admin, IMS Tickets) stay in Postgres
        if db == 'external_mysql':
            return False
            
        return db == 'default'