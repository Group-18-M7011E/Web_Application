from flask_sqlalchemy import SQLAlchemy

# Created once here and bound to the Flask app in create_app(); models import it from here.
db = SQLAlchemy()
