# EL-SADEEK D DON — Django Website
## Complete Setup & Deployment Guide (PythonAnywhere)

---

## STEP 1 — Sign Up on PythonAnywhere

1. Go to https://www.pythonanywhere.com
2. Click "Start running Python online in less than a minute"
3. Choose "Create a Beginner account" (FREE)
4. Pick a username — this becomes your website URL:
   → https://YOURUSERNAME.pythonanywhere.com
5. Verify your email

---

## STEP 2 — Upload Your Project Files

1. Log in to PythonAnywhere
2. Click the **Files** tab at the top
3. Click **Upload a file** and upload the ZIP file of this project
   (zip the entire `elsadeek` folder first)
4. Open a **Bash console** (click Consoles → Bash)
5. Unzip the project:
   ```bash
   unzip elsadeek.zip
   ```

---

## STEP 3 — Install Dependencies

In the Bash console, run these commands one by one:

```bash
# Go into your project folder
cd elsadeek

# Install all required packages
pip3 install --user -r requirements.txt
```

---

## STEP 4 — Set Up Your .env File

```bash
# Copy the example env file
cp .env.example .env

# Edit it with your details
nano .env
```

Change these values in the .env file:
- `SECRET_KEY` → any long random string (e.g. paste 50 random characters)
- `ALLOWED_HOSTS` → replace `yourusername` with YOUR PythonAnywhere username

Press `Ctrl+X`, then `Y`, then `Enter` to save.

---

## STEP 5 — Set Up the Database

```bash
# Still inside the elsadeek folder:
python3 manage.py migrate
python3 manage.py collectstatic --noinput
```

---

## STEP 6 — Create Your Admin (Superuser) Account

```bash
python3 manage.py createsuperuser
```

Enter:
- Username: (pick one, e.g. `elsadeek_admin`)
- Email: (your email)
- Password: (strong password — you'll use this to log in to /admin-panel/)

---

## STEP 7 — Configure the Web App on PythonAnywhere

1. Click the **Web** tab at the top of PythonAnywhere
2. Click **Add a new web app**
3. Click **Next** → Choose **Manual configuration** → Choose **Python 3.10**
4. Click **Next** to finish

Now configure:

### Source code:
```
/home/YOURUSERNAME/elsadeek
```

### Working directory:
```
/home/YOURUSERNAME/elsadeek
```

### WSGI configuration file:
Click the link to edit the WSGI file, then **delete everything** and paste:

```python
import os
import sys

path = '/home/YOURUSERNAME/elsadeek'
if path not in sys.path:
    sys.path.insert(0, path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'elsadeek.settings'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```
(Replace YOURUSERNAME with your actual PythonAnywhere username)
Click **Save**.

### Static files:
Scroll down to "Static files" section and add:
- URL: `/static/`
- Directory: `/home/YOURUSERNAME/elsadeek/staticfiles`

---

## STEP 8 — Reload & Visit Your Site

1. Scroll to the top of the Web tab
2. Click the big green **Reload** button
3. Visit: `https://YOURUSERNAME.pythonanywhere.com`

---

## YOUR WEBSITE PAGES

| Page | URL |
|------|-----|
| Login | /login/ |
| Sign Up | /signup/ |
| Profile | /profile/ |
| Admin Panel | /admin-panel/ |
| Django Admin | /django-admin/ |

---

## UPDATING ACCOUNT NUMBERS

To update your bank account numbers displayed on the site:
1. Log in as admin
2. Go to `/admin-panel/`
3. On the Dashboard, find the "Bank Accounts" card
4. Click **Edit** and update the numbers
5. Click **Save Changes**

---

## TROUBLESHOOTING

**Site shows error 500:**
- Check the error log in the Web tab on PythonAnywhere
- Make sure you ran `migrate` and `collectstatic`
- Check your `.env` file has the right ALLOWED_HOSTS

**Static files (logo/CSS) not loading:**
- Make sure you ran `python3 manage.py collectstatic`
- Check the Static files path in the Web tab

**Can't log in to admin panel:**
- Make sure you created a superuser with `createsuperuser`
- The admin panel requires `is_staff=True` on the user account
