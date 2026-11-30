# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

from flask import abort, current_app, redirect, render_template, session, url_for
from flask_login import current_user, login_user, logout_user

from apps import db, login_manager
from apps.authentication import blueprint
from apps.authentication.forms import CreateAccountForm, LoginForm
from apps.authentication.models import Users
from apps.authentication.util import verify_pass


@blueprint.route('/')
def route_default():
    return redirect(url_for('authentication_blueprint.login'))


# Login & Registration

@blueprint.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home_blueprint.index'))

    login_form = LoginForm()
    if login_form.validate_on_submit():
        user = db.session.execute(
            db.select(Users).filter_by(USERNAME=login_form.username.data)
        ).scalar_one_or_none()

        if user and verify_pass(login_form.password.data, user.PASSWORD):
            session.clear()
            login_user(user)
            return redirect(url_for('home_blueprint.index'))

        return render_template('accounts/login.html',
                               msg='Wrong username or password',
                               form=login_form)

    return render_template('accounts/login.html', form=login_form)


@blueprint.route('/register', methods=['GET', 'POST'])
def register():
    if not current_app.config.get('ALLOW_REGISTRATION', True):
        abort(404)

    create_account_form = CreateAccountForm()
    if create_account_form.validate_on_submit():
        username = create_account_form.username.data.strip()
        email = create_account_form.email.data.strip().lower()

        if db.session.execute(db.select(Users).filter_by(USERNAME=username)).first():
            return render_template('accounts/register.html',
                                   msg='Username already registered',
                                   success=False,
                                   form=create_account_form)

        if db.session.execute(db.select(Users).filter_by(EMAIL=email)).first():
            return render_template('accounts/register.html',
                                   msg='Email already registered',
                                   success=False,
                                   form=create_account_form)

        db.session.add(Users(username, email, create_account_form.password.data))
        db.session.commit()

        return render_template('accounts/register.html',
                               msg='Account created. You can sign in now.',
                               success=True,
                               form=create_account_form)

    msg = None
    if create_account_form.errors:
        msg = 'Check the form: ' + '; '.join(
            '{}: {}'.format(field, ', '.join(errors))
            for field, errors in create_account_form.errors.items())
    return render_template('accounts/register.html', msg=msg, form=create_account_form)


@blueprint.route('/logout')
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('authentication_blueprint.login'))


# Errors

@login_manager.unauthorized_handler
def unauthorized_handler():
    return redirect(url_for('authentication_blueprint.login'))


@blueprint.app_errorhandler(403)
def access_forbidden(error):
    return render_template('home/page-403.html'), 403


@blueprint.app_errorhandler(404)
def not_found_error(error):
    return render_template('home/page-404.html'), 404


@blueprint.app_errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('home/page-500.html'), 500
