
import os, io, sqlite3, hashlib, re
from collections import Counter
from datetime import datetime
from flask import Flask, request, redirect, session, render_template_string, send_file, g
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "changez-moi")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")   # À CHANGER
DB = "colpobi.db"
ECOLE = "COLPOBI"

CRITERES = [
 ("frais", "Frais de scolarité", "Le montant est-il raisonnable et les modalités de paiement adaptées ?"),
 ("serieux", "Sérieux de l'établissement", "Ponctualité, organisation, respect du calendrier et des engagements."),
 ("discipline", "Discipline", "Ordre, respect du règlement, sécurité des élèves."),
 ("performance", "Performance des élèves", "Résultats, taux de réussite, progrès de votre enfant."),
 ("enseignement", "Qualité des enseignements", "Compétence, assiduité et pédagogie des enseignants."),
 ("enseignants", "Traitement des enseignants", "Conditions de travail et considération du personnel enseignant (selon ce que vous observez)."),
 ("principal", "Gestion du principal", "Leadership, écoute des parents, transparence, communication."),
]
CLASSES = ["6ème","5ème","4ème","3ème","2nde","1ère","Terminale","Autre"]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def close(e=None):
    d = g.pop("db", None)
    if d: d.close()
def init():
    c = sqlite3.connect(DB)
    cols = ",".join(f"{k} INTEGER" for k,_,_ in CRITERES)
    c.execute(f"""CREATE TABLE IF NOT EXISTS avis(id INTEGER PRIMARY KEY AUTOINCREMENT,
      date TEXT, tel_hash TEXT UNIQUE, nom TEXT, classe TEXT, {cols},
      points_forts TEXT, a_ameliorer TEXT, recommandations TEXT)""")
    c.commit(); c.close()
init()


CRIT_EN = {
 "frais":("Tuition fees","Are fees reasonable and payment terms suitable?"),
 "serieux":("School seriousness","Punctuality, organisation, respect of calendar and commitments."),
 "discipline":("Discipline","Order, respect of rules, student safety."),
 "performance":("Student performance","Results, pass rate, your child's progress."),
 "enseignement":("Teaching quality","Teachers' skills, attendance and teaching method."),
 "enseignants":("Treatment of teachers","Working conditions and consideration of teaching staff (as you observe)."),
 "principal":("Principal's management","Leadership, listening to parents, transparency, communication."),
}
TX = {
 "fr":{"title":"Avis des parents","intro":"Votre opinion nous aide à nous améliorer. Notez de 1 (très insatisfait) à 5 (très satisfait). Un seul avis par parent.",
  "tel":"Téléphone (sert uniquement à éviter les doublons, jamais affiché)","nom":"Nom (facultatif)","classe":"Classe de votre enfant",
  "forts":"Points forts","amel":"Points à améliorer","reco":"Recommandations","send":"Envoyer mon avis","thanks":"Merci pour votre avis !",
  "dup":"Un avis a déjà été enregistré avec ce numéro.","badtel":"Numéro de téléphone invalide.","rateall":"Veuillez noter tous les critères.",
  "niv":["Critique","Insuffisant","Moyen","Bon","Excellent"],"noavis":"Aucun avis collecté.",
  "rep":"Rapport d'évaluation du collège","gen":"Généré le","avis":"avis de parents","classe_f":"Classe",
  "h1":"1. Synthèse générale","h2":"2. Statistiques par critère","crit":"Critère","moy":"Moyenne /5","niveau":"Niveau","sat":"% satisfaits (4-5)",
  "glob":"GLOBAL","dist":"Répartition des notes","bycl":"Répondants par classe","nb":"Nb de parents","note":"Note","avg":"Note moyenne /5",
  "h3":"3. Points forts cités","h4":"4. Points à améliorer","h5":"5. Recommandations des parents","h6":"6. Priorités d'action suggérées",
  "mots":"Mots récurrents","act":"analyser les commentaires associés et définir une action avec échéance.",
  "all":"Toutes les classes"},
 "en":{"title":"Parents' feedback","intro":"Your opinion helps us improve. Rate from 1 (very dissatisfied) to 5 (very satisfied). One response per parent.",
  "tel":"Phone number (only used to prevent duplicates, never displayed)","nom":"Name (optional)","classe":"Your child's class",
  "forts":"Strengths","amel":"Areas to improve","reco":"Recommendations","send":"Submit my feedback","thanks":"Thank you for your feedback!",
  "dup":"A response has already been recorded with this number.","badtel":"Invalid phone number.","rateall":"Please rate all criteria.",
  "niv":["Critical","Insufficient","Average","Good","Excellent"],"noavis":"No feedback collected.",
  "rep":"Evaluation report of the school","gen":"Generated on","avis":"parent responses","classe_f":"Class",
  "h1":"1. Overall summary","h2":"2. Statistics by criterion","crit":"Criterion","moy":"Average /5","niveau":"Level","sat":"% satisfied (4-5)",
  "glob":"OVERALL","dist":"Rating distribution","bycl":"Respondents by class","nb":"No. of parents","note":"Rating","avg":"Average rating /5",
  "h3":"3. Strengths mentioned","h4":"4. Areas to improve","h5":"5. Parents' recommendations","h6":"6. Suggested action priorities",
  "mots":"Recurring words","act":"review related comments and set an action with a deadline.",
  "all":"All classes"},
}
def getlang():
    l = request.values.get("lang","fr"); return l if l in TX else "fr"
def crit(lang):
    return [(k,t,d) for k,t,d in CRITERES] if lang=="fr" else [(k,CRIT_EN[k][0],CRIT_EN[k][1]) for k,_,_ in CRITERES]

FORM = """<!doctype html><html lang="{{lang}}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{x.title}} - {{e}}</title>
<style>body{font-family:Arial;background:#f3f6fb;margin:0}.w{max-width:720px;margin:auto;padding:16px}
.c{background:#fff;border-radius:10px;padding:16px;margin:12px 0;box-shadow:0 1px 4px #0002}
h1{color:#1b3a6b}label{font-weight:bold}small{color:#666;display:block}
input[type=text],input[type=tel],select,textarea{width:100%;padding:8px;margin:6px 0;box-sizing:border-box}
.s label{font-weight:normal;margin-right:10px;display:inline-block}
button{background:#1b3a6b;color:#fff;border:0;padding:12px 24px;border-radius:6px;font-size:16px}
.err{color:#b00020}</style></head><body><div class="w">
<p style="text-align:right"><a href="/?lang=fr">Français</a> | <a href="/?lang=en">English</a></p>
<h1>{{e}} – {{x.title}}</h1><p>{{x.intro}}</p>
{% if err %}<p class="err">{{err}}</p>{% endif %}
<form method="post"><input type="hidden" name="lang" value="{{lang}}">
<div class="c"><label>{{x.tel}}</label><input type="tel" name="tel" required>
<label>{{x.nom}}</label><input type="text" name="nom">
<label>{{x.classe}}</label><select name="classe">{% for c in classes %}<option>{{c}}</option>{% endfor %}</select></div>
{% for k,t,d in crit %}<div class="c s"><label>{{t}}</label><small>{{d}}</small>
{% for i in range(1,6) %}<label><input type="radio" name="{{k}}" value="{{i}}" required> {{i}}</label>{% endfor %}</div>{% endfor %}
<div class="c"><label>{{x.forts}}</label><textarea name="points_forts" rows="3"></textarea>
<label>{{x.amel}}</label><textarea name="a_ameliorer" rows="3"></textarea>
<label>{{x.reco}}</label><textarea name="recommandations" rows="3"></textarea></div>
<button>{{x.send}}</button></form></div></body></html>"""

@app.route("/", methods=["GET","POST"])
def form():
    err = None; lang = getlang(); x = TX[lang]
    if request.method == "POST":
        f = request.form
        tel = re.sub(r"\D","",f.get("tel",""))
        if len(tel) < 8: err = x["badtel"]
        else:
            h = hashlib.sha256(tel.encode()).hexdigest()
            try:
                vals = [int(f[k]) for k,_,_ in CRITERES]
                if not all(1<=v<=5 for v in vals): raise ValueError
                cols = ",".join(k for k,_,_ in CRITERES)
                db().execute(f"INSERT INTO avis(date,tel_hash,nom,classe,{cols},points_forts,a_ameliorer,recommandations) VALUES(?,?,?,?,{','.join('?'*len(vals))},?,?,?)",
                  [datetime.now().isoformat(timespec='seconds'),h,f.get("nom","")[:80],f.get("classe","")]+vals+
                  [f.get("points_forts","")[:1500],f.get("a_ameliorer","")[:1500],f.get("recommandations","")[:1500]])
                db().commit(); return f"<h2 style='font-family:Arial;text-align:center;margin-top:60px'>{x['thanks']}</h2>"
            except sqlite3.IntegrityError: err = x["dup"]
            except (ValueError,KeyError): err = x["rateall"]
    return render_template_string(FORM, e=ECOLE, crit=crit(lang), classes=CLASSES, err=err, lang=lang, x=x)

def need_admin(): return session.get("admin")

LOGIN = "<form method=post style='font-family:Arial;max-width:300px;margin:80px auto'><h3>Administration {{e}}</h3><input type=password name=p placeholder='Mot de passe' style='width:100%;padding:8px'><br><br><button>Entrer</button></form>"
@app.route("/admin/login", methods=["GET","POST"])
def login():
    if request.method=="POST" and request.form.get("p")==ADMIN_PASSWORD:
        session["admin"]=True; return redirect("/admin")
    return render_template_string(LOGIN, e=ECOLE)

def stats(classe=""):
    if classe: rows = db().execute("SELECT * FROM avis WHERE classe=?",(classe,)).fetchall()
    else: rows = db().execute("SELECT * FROM avis").fetchall()
    n = len(rows); moy = {}; dist = {}
    for k,_,_ in CRITERES:
        v=[r[k] for r in rows]
        moy[k] = round(sum(v)/n,2) if n else 0
        dist[k] = [v.count(i) for i in range(1,6)]
    glob = round(sum(moy.values())/len(moy),2) if n else 0
    return rows,n,moy,dist,glob,Counter(r["classe"] for r in rows)

STOP=set("le la les de des du un une et en à a au aux est sont pour que qui dans par sur pas ne il elle ils on nous vous je ce se sa son ses leur leurs plus très trop mais ou où avec sans y d l s c n qu the and for are with that this have not our they their from les".split())
def themes(rows, champ, top=8):
    c=Counter()
    for r in rows:
        for w in re.findall(r"[a-zàâçéèêëîïôûùüÿœ]{4,}", (r[champ] or "").lower()):
            if w not in STOP: c[w]+=1
    return c.most_common(top)

def niveau(m,lang="fr"):
    N=TX[lang]["niv"]
    return N[4] if m>=4.5 else N[3] if m>=3.8 else N[2] if m>=3 else N[1] if m>=2 else N[0]

def synthese(n,moy,glob,lang="fr"):
    x=TX[lang]
    if not n: return x["noavis"]
    cr=crit(lang); tri=sorted(cr,key=lambda c:moy[c[0]],reverse=True)
    fortes=[f"{t} ({moy[k]}/5)" for k,t,_ in tri[:2]]; faibles=[f"{t} ({moy[k]}/5)" for k,t,_ in tri[-2:]]
    low=[t for k,t,_ in cr if moy[k]<3]
    if lang=="fr":
        s=f"Sur {n} avis de parents, la satisfaction globale est de {glob}/5 ({niveau(glob,lang).lower()}). Points les mieux notés : {', '.join(fortes)}. Points les plus faibles : {', '.join(faibles)}."
        if low: s+=f" Attention prioritaire requise sur : {', '.join(low)}."
    else:
        s=f"Based on {n} parent responses, overall satisfaction is {glob}/5 ({niveau(glob,lang).lower()}). Best rated: {', '.join(fortes)}. Weakest: {', '.join(faibles)}."
        if low: s+=f" Priority attention needed on: {', '.join(low)}."
    return s

def verbatims(rows, champ, k=6):
    out=[r[champ].strip() for r in rows if r[champ] and r[champ].strip()]
    return sorted(out,key=len,reverse=True)[:k]

@app.route("/admin")
def admin():
    if not need_admin(): return redirect("/admin/login")
    lang=getlang(); x=TX[lang]; classe=request.args.get("classe","")
    rows,n,moy,dist,glob,pc = stats(classe)
    opts=f"<option value=''>{x['all']}</option>"+"".join(f"<option {'selected' if c==classe else ''}>{c}</option>" for c in CLASSES)
    h=f"<body style='font-family:Arial;max-width:800px;margin:auto'><h2>{ECOLE}</h2>"
    h+=f"<form method=get>Langue/Language: <select name=lang><option value=fr {'selected' if lang=='fr' else ''}>Français</option><option value=en {'selected' if lang=='en' else ''}>English</option></select> {x['classe_f']}: <select name=classe>{opts}</select> <button>OK</button></form>"
    h+=f"<p>{n} {x['avis']} – <b>{glob}/5</b></p><table border=1 cellpadding=6 style='border-collapse:collapse'>"
    for k,t,_ in crit(lang): h+=f"<tr><td>{t}</td><td>{moy[k]}/5</td><td>{niveau(moy[k],lang)}</td></tr>"
    q=f"?lang={lang}&classe={classe}"
    h+="</table><p>"+synthese(n,moy,glob,lang)+f"</p><p><a href='/admin/rapport.pdf{q}'><b>PDF</b></a> | <a href='/admin/export.csv'>CSV</a> | <a href='/?lang={lang}'>Form</a></p></body>"
    return h

@app.route("/admin/export.csv")
def export():
    if not need_admin(): return redirect("/admin/login")
    import csv
    rows=db().execute("SELECT * FROM avis").fetchall(); s=io.StringIO(); w=csv.writer(s)
    if rows: w.writerow(rows[0].keys()); [w.writerow(list(r)) for r in rows]
    b=io.BytesIO(s.getvalue().encode("utf-8-sig")); return send_file(b,mimetype="text/csv",as_attachment=True,download_name="avis.csv")

def fig_png(fig):
    b=io.BytesIO(); fig.savefig(b,format="png",dpi=150,bbox_inches="tight"); plt.close(fig); b.seek(0); return b

@app.route("/admin/rapport.pdf")
def rapport():
    if not need_admin(): return redirect("/admin/login")
    lang=getlang(); x=TX[lang]; classe=request.args.get("classe","")
    rows,n,moy,dist,glob,pc = stats(classe); cr=crit(lang)
    st=getSampleStyleSheet(); buf=io.BytesIO()
    doc=SimpleDocTemplate(buf,pagesize=A4,leftMargin=2*cm,rightMargin=2*cm,topMargin=2*cm,bottomMargin=2*cm,title=f"{ECOLE}")
    sub=f"{x['gen']} {datetime.now():%d/%m/%Y} – {n} {x['avis']}"+(f" – {x['classe_f']}: {classe}" if classe else "")
    E=[Paragraph(f"{x['rep']} {ECOLE}",st["Title"]),Paragraph(sub,st["Normal"]),Spacer(1,12),
       Paragraph(x["h1"],st["Heading2"]),Paragraph(synthese(n,moy,glob,lang),st["BodyText"]),Spacer(1,8)]
    if n:
        data=[[x["crit"],x["moy"],x["niveau"],x["sat"]]]
        for k,t,_ in cr:
            data.append([t,f"{moy[k]}",niveau(moy[k],lang),f"{round(100*(dist[k][3]+dist[k][4])/n)}%"])
        data.append([x["glob"],f"{glob}",niveau(glob,lang),""])
        t=Table(data,colWidths=[6.5*cm,3*cm,3.5*cm,4*cm])
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#1b3a6b")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
          ("GRID",(0,0),(-1,-1),.5,colors.grey),("FONTNAME",(0,-1),(-1,-1),"Helvetica-Bold"),("ROWBACKGROUNDS",(0,1),(-1,-2),[colors.white,colors.HexColor("#eef2f9")])]))
        E+=[Paragraph(x["h2"],st["Heading2"]),t,Spacer(1,10)]
        labels=[t for _,t,_ in cr]; vals=[moy[k] for k,_,_ in cr]
        fig,ax=plt.subplots(figsize=(7,3.6))
        cols=["#2e7d32" if v>=3.8 else "#f9a825" if v>=3 else "#c62828" for v in vals]
        ax.barh(labels[::-1],vals[::-1],color=cols[::-1]); ax.set_xlim(0,5); ax.set_xlabel(x["avg"])
        for i,v in enumerate(vals[::-1]): ax.text(v+.05,i,str(v),va="center")
        E.append(Image(fig_png(fig),16*cm,8.2*cm))
        fig,ax=plt.subplots(figsize=(7,3.4)); bottom=[0]*len(cr)
        pal=["#c62828","#ef6c00","#fbc02d","#7cb342","#2e7d32"]
        for i in range(5):
            v=[dist[k][i] for k,_,_ in cr]
            ax.bar(range(len(v)),v,bottom=bottom,color=pal[i],label=str(i+1)); bottom=[p+q for p,q in zip(bottom,v)]
        ax.set_xticks(range(len(labels))); ax.set_xticklabels([l.split()[0] for l in labels],rotation=30); ax.legend(title=x["note"],ncol=5,fontsize=7); ax.set_ylabel(x["nb"])
        E+=[Spacer(1,8),Paragraph(x["dist"],st["Heading3"]),Image(fig_png(fig),16*cm,7.7*cm)]
        if len(pc)>1:
            fig,ax=plt.subplots(figsize=(4.5,3.2)); ax.pie(list(pc.values()),labels=list(pc.keys()),autopct="%1.0f%%")
            E+=[Paragraph(x["bycl"],st["Heading3"]),Image(fig_png(fig),9*cm,6.4*cm)]
        E.append(PageBreak())
        for titre,champ in [(x["h3"],"points_forts"),(x["h4"],"a_ameliorer"),(x["h5"],"recommandations")]:
            E.append(Paragraph(titre,st["Heading2"]))
            th=themes(rows,champ)
            if th: E.append(Paragraph(f"<b>{x['mots']} :</b> "+", ".join(f"{w} ({c})" for w,c in th),st["BodyText"]))
            for v in verbatims(rows,champ): E.append(Paragraph("• "+v.replace("&","&amp;").replace("<","&lt;"),st["BodyText"]))
            E.append(Spacer(1,8))
        E.append(Paragraph(x["h6"],st["Heading2"]))
        for k,t,_ in sorted(cr,key=lambda c:moy[c[0]])[:3]:
            E.append(Paragraph(f"• <b>{t}</b> ({moy[k]}/5, {niveau(moy[k],lang).lower()}) : {x['act']}",st["BodyText"]))
    doc.build(E); buf.seek(0)
    suffix=f"_{classe}" if classe else ""
    return send_file(buf,mimetype="application/pdf",as_attachment=True,download_name=f"rapport_{ECOLE}{suffix}_{lang}_{datetime.now():%Y%m%d}.pdf")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
