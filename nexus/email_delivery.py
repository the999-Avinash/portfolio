"""Opt-in email delivery for verification and password reset.
SMTP configuration is operator-owned. Never log messages, codes or credentials.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage

def configured_mailer():
    host=os.getenv('NEXUS_SMTP_HOST','');sender=os.getenv('NEXUS_SMTP_FROM','')
    user=os.getenv('NEXUS_SMTP_USER','');password=os.getenv('NEXUS_SMTP_PASSWORD','')
    if not any((host,sender,user,password)): return None
    if not all((host,sender,user,password)) or any(c in sender for c in '\r\n'):
        raise RuntimeError('Incomplete SMTP configuration')
    def send(address,purpose,code):
        msg=EmailMessage()
        msg['From']=sender;msg['To']=address
        msg['Subject']='Nexus account verification' if purpose=='verify' else 'Nexus password reset'
        msg.set_content('Your single-use Nexus '+purpose+' code:\n\n'+code+'\n\nExpires in 15 minutes. Enter it only in your Nexus account. If you did not request this, ignore this message.')
        try:
            with smtplib.SMTP_SSL(host,465,timeout=8,context=ssl.create_default_context()) as smtp:
                smtp.login(user,password);smtp.send_message(msg)
        except (OSError,smtplib.SMTPException) as exc:
            raise ValueError('Email delivery unavailable') from exc
    return send
