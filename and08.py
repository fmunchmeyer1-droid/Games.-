from android40 import page_data

def modules(c,query=''):return page_data(c,'RPG40',query)
def message(c,recipient,body):
 if not body.strip() or len(body)>500 or not recipient.isalnum():raise ValueError('Ungültige Nachricht')
 return c.execute('rpg40 message '+recipient+' '+body)
