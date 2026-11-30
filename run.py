from dotenv import load_dotenv
from flask_migrate import Migrate
from sqlalchemy.engine import make_url

load_dotenv()

from apps import create_app, db  # noqa: E402  (settings are read from the environment)
from apps.config import config_dict, env_flag  # noqa: E402

# Never run with DEBUG=True in production.
DEBUG = env_flag('DEBUG')
app_config = config_dict['Debug' if DEBUG else 'Production']

app = create_app(app_config)
Migrate(app, db)

if DEBUG:
    app.logger.info('DEBUG = True')
    app.logger.info('Database = %s',
                    make_url(app_config.SQLALCHEMY_DATABASE_URI).render_as_string(hide_password=True))

if __name__ == '__main__':
    app.run()
