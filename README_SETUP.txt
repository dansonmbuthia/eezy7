Eezy IMS - Granular Roles Build

Included:
- Dynamic Role model
- Permission model with editable rights
- System seed roles: Admin, QC Admin, QC, User
- Invite-based registration
- QC assignment, submission, approval/rejection flow
- Completed report PDF export and email

Recommended install:
pip install django psycopg2-binary mysqlclient pillow reportlab

Environment variables for email:
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=yourgmail@gmail.com
EMAIL_HOST_PASSWORD=your_app_password
DEFAULT_FROM_EMAIL=yourgmail@gmail.com

Run:
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:8003

Notes:
- PostgreSQL remains the app database.
- MySQL remains external lookup database via external_db.
- After migration, check seeded roles and permissions under Roles & Rights.


Post-update steps:
1. python manage.py migrate
2. python manage.py collectstatic --noinput
3. Ensure logo-primary.png and logo-mark.png are placed in IMS/static/IMS/img/ if branding images are available.
4. Active invite links now expire after 15 minutes and cannot be regenerated until expiry.
