"""
Team Goobers - Video Game Library and User Reviews Database
Minimal web UI (Flask + MySQL).

Run:   pip install -r requirements.txt
       python app.py            (then open http://127.0.0.1:5000)

Database connection comes from environment variables (see README):
       DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME

Every page has a "SQL used on this page" box at the bottom that shows the
exact statements that ran, which is what we use during the demo.
All SQL lives in queries.py; this file only wires it to pages and forms.
"""
import os
import secrets

import mysql.connector
from flask import Flask, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from queries import Q

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'goobers-dev-key')

DB = dict(
    host=os.environ.get('DB_HOST', '127.0.0.1'),
    port=int(os.environ.get('DB_PORT', '3306')),
    user=os.environ.get('DB_USER', 'root'),
    password=os.environ.get('DB_PASSWORD', ''),
    database=os.environ.get('DB_NAME', 'video_game_db'),
)
if os.environ.get('DB_SOCKET'):
    DB['unix_socket'] = os.environ['DB_SOCKET']


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def db():
    """One connection per request, closed in teardown()."""
    if 'conn' not in g:
        g.conn = mysql.connector.connect(**DB)
        g.used = []                      # queries shown in the SQL box
    return g.conn


@app.teardown_appcontext
def teardown(_exc):
    conn = g.pop('conn', None)
    if conn is not None:
        conn.close()


def note(qid):
    """Remember that a query ran so the page can show it."""
    db()
    if qid not in [u['id'] for u in g.used]:
        g.used.append(Q[qid])


def run(qid, **params):
    """Run a SELECT from queries.py and return (column names, rows)."""
    cur = db().cursor()
    cur.execute(Q[qid]['sql'], params)
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description]
    cur.close()
    if not qid.startswith('L'):
        note(qid)
    return cols, rows


def rows_of(qid, **params):
    return run(qid, **params)[1]


# What each action says when it works, and how its error message starts.
MESSAGES = {
    'U1': ('Started a new guest session.', "Couldn't start a guest session."),
    'U2': ('', ''),
    'U3': ('', "Couldn't create the account."),
    'U4': ('Role added.', "Couldn't add that role."),
    'U5': ('', ''),
    'U6': ('Role removed.', "Couldn't remove that role."),
    'U7': ('Review posted.', "Couldn't post your review."),
    'U8': ('Review updated.', "Couldn't update your review."),
    'U9': ('Review deleted.', "Couldn't delete that review."),
    'U10': ('Added to your library.', "Couldn't add that game to your library."),
    'U11': ('Added to your wishlist.', "Couldn't add that game to your wishlist."),
    'U12': ('Removed from your wishlist.', "Couldn't remove that game."),
    'U13': ('Friend added.', "Couldn't add that friend."),
    'U14': ('Friend removed.', "Couldn't remove that friend."),
    'U15': ('Game added.', "Couldn't add the game."),
    'U16': ('Changes saved.', "Couldn't save the game."),
    'U17': ('Game deleted, along with its reviews and list entries.', "Couldn't delete the game."),
    'U18': ("You're now watching this player.", "Couldn't add that player."),
    'U19': ('Permission granted.', "Couldn't grant that permission."),
    'U20': ('Permission removed.', "Couldn't remove that permission."),
    'U21': ('User deleted.', "Couldn't delete that user."),
    'U22': ('Email updated.', "Couldn't update the email."),
}

# Plain-English versions of our CHECK constraints.
CHECKS = {
    'chk_user_email': "That email doesn't look right. It needs an @ and a dot, like name@site.com.",
    'chk_user_username': 'The username is empty.',
    'chk_review_rating': 'Ratings have to be from 1 to 5.',
    'chk_review_title': 'The review title is just spaces.',
    'chk_videogame_title': 'The game needs a title.',
    'chk_videogame_platform': 'The game needs a platform.',
    'chk_videogame_releaseDate': 'The release date has to be 1950 or later.',
}

# Duplicate-key errors, worded for the action that caused them.
DUPLICATES = {
    'U3': 'That username or email is already taken.',
    'U4': 'They already have that role.',
    'U7': 'You already reviewed this game. Edit your review instead.',
    'U10': 'That game is already in your library.',
    'U11': 'That game is already on your wishlist.',
    'U13': "You're already friends.",
    'U18': 'You already watch this player.',
    'U19': 'That role already has this permission.',
}

OTHER_ERRORS = {
    1452: "That game or user doesn't exist.",
    1048: 'A required field was left empty.',
    1406: 'One of the values is too long.',
    1292: "That date isn't valid.",
    1366: 'One of the values is the wrong type.',
}


def say(qid, text, kind='ok'):
    """Show a message at the top of the page, tagged with the query that ran."""
    flash(f'{qid}|{text}', kind)


def change(qid, **params):
    """Run an INSERT/UPDATE/DELETE. Returns True on success; on failure it
    rolls back and shows the reason (constraint or trigger message)."""
    conn = db()
    cur = conn.cursor()
    try:
        cur.execute(Q[qid]['sql'], params)
        conn.commit()
        return cur
    except mysql.connector.Error as e:
        conn.rollback()
        if e.errno == 3819:                       # CHECK constraint
            name = e.msg.split("'")[1]
            msg = f'{CHECKS.get(name, "The database blocked that value.")} (CHECK {name})'
        elif e.errno == 1644:                     # SIGNAL from a trigger
            msg = e.msg.rstrip('.') + '. (trigger)'
        elif e.errno == 1062:                     # primary key or UNIQUE
            msg = DUPLICATES.get(qid, 'That already exists.') + ' (duplicate key)'
        else:
            msg = OTHER_ERRORS.get(e.errno, e.msg)
        say(qid, f'{MESSAGES[qid][1]} {msg}', 'error')
        return None


# ---------------------------------------------------------------------------
# One endpoint for every form that changes data.
# The form sends q=<query id> plus fields named like the query's parameters.
# ---------------------------------------------------------------------------
@app.post('/do')
def do():
    qid = request.form['q']
    back = request.form.get('next') or url_for('home')
    if qid not in Q or Q[qid]['kind'] != 'crud':
        flash('?|Unknown action.', 'error')
        return redirect(back)
    params = {k: request.form.get(k, '').strip() for k in Q[qid]['example']}

    if qid == 'U1':                                   # new guest session
        params['sessionID'] = 'session_id=' + secrets.token_hex(5)[:9]
        if change('U1', **params):
            say('U1', MESSAGES['U1'][0])
            return redirect(url_for('guest', session=params['sessionID']))
        return redirect(back)

    if qid == 'U3':                                   # register = U3 + U4 (+ U5)
        params['password'] = generate_password_hash(request.form.get('password', ''))
        cur = change('U3', **params)
        if cur:
            uid = cur.lastrowid
            change('U4', roleID=1, userID=uid)
            sess = request.form.get('sessionID', '')
            if sess:
                change('U5', userID=uid, sessionID=sess)
            say('U3', f'Welcome, {params["username"]}. Your account is ready.')
            return redirect(url_for('user', uid=uid))
        return redirect(back)

    if change(qid, **params):
        say(qid, MESSAGES[qid][0])
    return redirect(back)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get('/')
def home():
    ids = {name: uid for uid, name in rows_of('L1')}
    return render_template('home.html', top=run('C1', platform='', minReviews=2),
                           games=rows_of('L3'), ids=ids)


@app.get('/guest')
def guest():
    session = request.args.get('session', '')
    keyword = request.args.get('keyword', '')
    platform = request.args.get('platform', '')
    tr_platform = request.args.get('tr_platform', '')
    min_reviews = request.args.get('min_reviews', '2')
    min_reviews = int(min_reviews) if min_reviews.isdigit() else 2
    return render_template(
        'guest.html', session=session, keyword=keyword, platform=platform,
        tr_platform=tr_platform, min_reviews=min_reviews,
        sessions=rows_of('L6'), platforms=rows_of('L4'),
        search=run('S1', keyword=keyword, platform=platform),
        top=run('C1', platform=tr_platform, minReviews=min_reviews),
        viewed=run('S9'))


@app.get('/game/<int:game_id>')
def game(game_id):
    session = request.args.get('session', '')
    info = run('S2', gameID=game_id)[1]
    if not info:
        flash("S2|We couldn't find that game.", 'error')
        return redirect(url_for('guest'))
    if session:                                      # log the guest's view
        change('U2', sessionID=session, gameID=game_id)
        note('U2')
    return render_template('game.html', game_id=game_id, info=info[0],
                           reviews=run('S3', gameID=game_id), session=session)


@app.get('/user')
def user():
    uid = request.args.get('uid', type=int)
    ctx = dict(uid=uid, users=rows_of('L1'), games=rows_of('L3'),
               sessions=rows_of('L6'))
    if uid:
        ctx.update(
            library=run('S4', userID=uid), wishlist=run('S5', userID=uid),
            friends=run('S6', userID=uid), recs=run('C2', userID=uid),
            reviews=run('S7', userID=uid), perms=run('C3', userID=uid),
            username=dict(ctx['users']).get(uid, '?'))
    return render_template('user.html', **ctx)


@app.get('/moderator')
def moderator():
    mid = request.args.get('mid', type=int)
    max_rating = request.args.get('max_rating', '3')
    max_rating = int(max_rating) if max_rating.isdigit() else 3
    game_id = request.args.get('game', type=int)
    ctx = dict(mid=mid, mods=rows_of('L2', roleName='Moderator'),
               users=rows_of('L1'), games=rows_of('L3'), max_rating=max_rating,
               game_id=game_id)
    if mid:
        ctx.update(low=run('C4', modID=mid, maxRating=max_rating),
                   regulated=rows_of('L10', modID=mid))
    if game_id:
        ctx['game_reviews'] = rows_of('L9', gameID=game_id)
    return render_template('moderator.html', **ctx)


@app.get('/admin')
def admin():
    aid = request.args.get('aid', type=int)
    edit_id = request.args.get('edit', type=int)
    c5_platform = request.args.get('c5_platform', '')
    c7_min = request.args.get('c7_min', '2')
    c7_min = int(c7_min) if c7_min.isdigit() else 2
    ctx = dict(aid=aid, admins=rows_of('L2', roleName='Administrator'),
               users=rows_of('L1'), games=rows_of('L3'), roles=rows_of('L5'),
               perms=[(i, perm(c)) for i, c in rows_of('L11')], platforms=rows_of('L4'),
               edit_id=edit_id, c5_platform=c5_platform, c7_min=c7_min)
    if aid:
        ctx.update(user_roles=run('L8')[1], matrix=rows_of('L7'),
                   per_platform=run('S8'), want=run('C5', platform=c5_platform),
                   signups=run('C6'), reviewers=run('C7', minReviews=c7_min))
        if edit_id:
            r = run('S2', gameID=edit_id)[1]
            ctx['edit'] = r[0] if r else None
    return render_template('admin.html', **ctx)


@app.context_processor
def inject():
    return dict(used=lambda: g.get('used', []), Q=Q)


# ---------------------------------------------------------------------------
# Small display helpers for the templates
# ---------------------------------------------------------------------------
PLATFORM_HUES = {'switch': 352, 'playstation': 222, 'xbox': 135, 'pc': 214, 'mobile': 286}


def family(platform):
    p = (platform or '').lower()
    for key, name in [('switch', 'switch'), ('nintendo', 'switch'), ('playstation', 'playstation'),
                      ('ps', 'playstation'), ('xbox', 'xbox'), ('mobile', 'mobile')]:
        if key in p:
            return name
    return 'pc'


def _hash(text):
    return sum((i + 1) * ord(c) for i, c in enumerate(text or ''))


@app.template_filter('cover')
def cover(title, platform):
    """Each game gets a made-up cover in its platform's color, a little
    different per title so the shelf doesn't look like one block."""
    h = _hash(title)
    fam = family(platform)
    hue = PLATFORM_HUES[fam] + (h % 21) - 10
    if fam == 'pc':                      # PC games get a dark slate look
        light, sat = 24 + h % 9, 24
    else:
        light, sat = 30 + h % 13, 62
    return (f'--c1:hsl({hue} {sat}% {light}%);--c2:hsl({hue + 18} {sat + 8}% {light + 14}%);'
            f'--angle:{120 + h % 90}deg')


@app.template_filter('avatar')
def avatar(name):
    return f'--av:hsl({_hash(name) * 37 % 360} 55% 42%)'


@app.template_filter('initials')
def initials(name):
    parts = [p for p in (name or '?').replace('_', ' ').split() if p]
    return ''.join(p[0] for p in parts[:2]).upper()


@app.template_filter('nicedate')
def nicedate(d):
    return f'{d:%b} {d.day}, {d.year}' if d else ''


@app.template_filter('perm')
def perm(command):
    return (command or '').replace('_', ' ').capitalize()


app.jinja_env.globals['family'] = family


if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1', port=int(os.environ.get('PORT', '5000')))
