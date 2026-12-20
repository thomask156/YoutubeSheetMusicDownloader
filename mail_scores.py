"""Self-addressed messages only. No credentials or outbound email queue on disk."""
from email.message import EmailMessage
from email.policy import SMTP
import re,ssl,smtplib
import library

def message(params):
    address=params.get('address','').strip()
    if not re.fullmatch(r"[a-zA-Z0-9._%+'-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}",address):
        raise ValueError('Enter one email address.')
    selected=params.get('books')
    if not isinstance(selected,list) or not selected:raise ValueError('Select a PDF first.')
    msg=EmailMessage(policy=SMTP)
    msg['To']=address
    msg['From']=address
    files=library.files()
    titles=[]
    attachments=[]
    size=0
    for entry in selected:
        path=files.get(entry['id'])
        if not path or entry['revision']!=library.revision(path):raise ValueError('A PDF changed. Refresh the library and select it again.')
        size+=path.stat().st_size
        if size>17*1024*1024:raise ValueError('Send fewer PDFs at once. Attachments are limited to 17 MB before email encoding.')
        data=path.read_bytes()
        if not data.startswith(b'%PDF'):raise ValueError('One of the files is not a PDF.')
        source=library.source_url(path)
        titles.append(path.stem+('\n'+source if source else ''))
        attachments.append((path.name,data))
    msg['Subject']='PianoPress - '+(str(len(titles))+' scores' if len(titles)>1 else path.stem)
    msg.set_content('Your piano sheet music\n\n'+'\n\n'.join(titles))
    for name,data in attachments:
        msg.add_attachment(data,maintype='application',subtype='pdf',filename=name)
    return msg

def send(params):
    msg=message(params)
    password=params.get('password','').replace(' ','')
    if len(password)!=16:raise ValueError('Use a 16-character Google app password, not your regular password.')
    address=str(msg['To'])
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com',465,timeout=40,context=ssl.create_default_context()) as client:
            client.login(address,password)
            client.send_message(msg,from_addr=address,to_addrs=[address])
    except smtplib.SMTPAuthenticationError:
        raise ValueError('Gmail declined the login. Check your address and Google app password, or use a draft.') from None
    except (smtplib.SMTPException,OSError):
        raise ValueError('Could not confirm delivery. Check Sent mail before trying again.') from None

def draft(params):
    msg=message(params)
    msg['X-Unsent']='1'
    return msg.as_bytes()
