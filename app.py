import os, sqlite3, datetime
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, g
from flask_wtf.csrf import CSRFProtect

BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get('DATABASE_PATH', BASE_DIR / 'instance' / 'awadhya.db'))
app = Flask(__name__, instance_relative_config=True)
app.config.update(SECRET_KEY=os.environ.get('SECRET_KEY', 'change-this-secret-before-deploying'), MAX_CONTENT_LENGTH=1*1024*1024,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.environ.get('FLASK_ENV') == 'production')
CSRFProtect(app)

DIVISIONS = {
 'intelligence': {'name':'AWADHYA Intelligence','short':'Intelligence','eyebrow':'INTELLIGENCE / 01','tagline':'Turning information into intelligent action.','summary':'Applied artificial intelligence, machine learning and data science for useful, explainable and dependable systems.','accent':'violet','symbol':'✳','capabilities':['Artificial intelligence & machine learning','Data science & predictive analytics','Intelligent automation','Custom software & decision-support systems'],'products':[{'name':'AWADHYA Sentinel','status':'In development','desc':'An intelligent monitoring and analysis platform concept.'}], 'services':['AI/ML solution development','Data analysis & visualization','Predictive modelling','Workflow automation'], 'ongoing':['AWADHYA Sentinel — foundation and prototype'], 'upcoming':['Applied AI research and intelligent tools'], 'completed':[]},
 'security': {'name':'AWADHYA Security','short':'Security','eyebrow':'SECURITY / 02','tagline':'A more intelligent approach to digital protection.','summary':'Security-focused technology, monitoring concepts and digital protection systems designed around clarity, resilience and responsible innovation.','accent':'blue','symbol':'⬡','capabilities':['Cybersecurity research & awareness','Intelligent monitoring systems','Digital protection concepts','Security-focused software solutions'],'products':[{'name':'AWADHYA Sentinel','status':'In development','desc':'A planned intelligent monitoring and security platform.'}], 'services':['Security technology consulting','Monitoring-system prototyping','Security assessment support','Custom security software'], 'ongoing':['AWADHYA Sentinel — concept and architecture'], 'upcoming':['Intelligent security and monitoring solutions'], 'completed':[]},
 'interactive': {'name':'AWADHYA Interactive','short':'Interactive','eyebrow':'INTERACTIVE / 03','tagline':'Worlds to explore. Experiences to remember.','summary':'Interactive entertainment, game development and immersive digital experiences shaped by original ideas and technical craft.','accent':'magenta','symbol':'◈','capabilities':['Game development','3D environments & visualization','Interactive storytelling','Real-time interactive experiences'],'products':[{'name':'Project-X','status':'Portfolio project','desc':'A survival-horror game project in development.'},{'name':'Un-named Game','status':'Released prototype','desc':'An independently developed game prototype.'}], 'services':['Game development support','Unreal Engine prototyping','3D environment creation','Interactive experience development'], 'ongoing':['Project-X — development and redesign'], 'upcoming':['Original interactive worlds and experiences'], 'completed':['Un-named Game — prototype']}
}

PROJECTS = {
 'sentinel-intelligence': {'title':'AWADHYA Sentinel','department':'AWADHYA Intelligence','slug':'intelligence','status':'Ongoing','status_key':'ongoing','description':'An intelligent monitoring and analysis platform designed to bring useful signals, context and operational awareness into one coherent workspace.','overview':'Sentinel is being developed as an AWADHYA product initiative. The current focus is on its foundation, local-first architecture and a practical prototype.','highlights':['Local-first architecture direction','Monitoring and analysis workflow exploration','Prototype and foundation development']},
 'sentinel-security': {'title':'Sentinel Security Architecture','department':'AWADHYA Security','slug':'security','status':'Ongoing','status_key':'ongoing','description':'A security-focused exploration of intelligent monitoring, digital protection and responsible system design.','overview':'This workstream explores the security architecture and protection-oriented capabilities that may inform future AWADHYA Security products.','highlights':['Security use-case research','System architecture exploration','Responsible monitoring principles']},
 'project-x': {'title':'Project-X','department':'AWADHYA Interactive','slug':'interactive','status':'Ongoing','status_key':'ongoing','description':'A survival-horror game project set in a world shaped by an outbreak, abandoned locations and dangerous exploration.','overview':'Project-X is an original interactive entertainment project. Its experience direction includes exploration, mission-based progression and a redesigned top-down perspective.','highlights':['Survival-horror experience','Exploration and mission progression','Ongoing design and development']},
 'unnamed-game': {'title':'Un-named Game','department':'AWADHYA Interactive','slug':'interactive','status':'Released','status_key':'released','description':'An independently developed game prototype released as part of the studio portfolio.','overview':'This early release represents part of the creative and technical experimentation behind AWADHYA Interactive.','highlights':['Independently developed prototype','Interactive game experience','Portfolio release']},
}
SERVICES = {
 'ai-ml-development': {'title':'AI & Machine Learning Development','department':'AWADHYA Intelligence','slug':'intelligence','description':'Design and prototype machine-learning solutions for classification, prediction, anomaly detection and decision support.','deliverables':['Problem framing and data review','Model development and evaluation','Explainability and result visualization']},
 'data-analytics': {'title':'Data Analytics & Visualization','department':'AWADHYA Intelligence','slug':'intelligence','description':'Turn complex datasets into clear analysis, useful dashboards and actionable findings.','deliverables':['Data cleaning and exploratory analysis','Dashboards and visual reporting','Insight summaries and recommendations']},
 'cybersecurity-consulting': {'title':'Security Technology Consulting','department':'AWADHYA Security','slug':'security','description':'Explore security requirements, risks and technology approaches for digital products and monitoring workflows.','deliverables':['Initial requirements discussion','Security-focused design review','Practical improvement roadmap']},
 'monitoring-prototypes': {'title':'Intelligent Monitoring Prototypes','department':'AWADHYA Security','slug':'security','description':'Prototype monitoring concepts that make important system activity easier to understand.','deliverables':['Use-case definition','Prototype workflow','Technical feasibility notes']},
 'unreal-prototyping': {'title':'Unreal Engine Prototyping','department':'AWADHYA Interactive','slug':'interactive','description':'Build and refine interactive prototypes, gameplay systems and real-time experiences.','deliverables':['Gameplay and interaction prototype','Blueprint implementation','Iteration and performance review']},
 '3d-environments': {'title':'3D Environments & Interactive Experiences','department':'AWADHYA Interactive','slug':'interactive','description':'Create real-time environments and immersive visual experiences for games and interactive applications.','deliverables':['Environment blockout and composition','3D scene development','Interactive presentation']},
}

def get_db():
    if 'db' not in g:
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(DATABASE); g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def close_db(error=None):
    db=g.pop('db',None)
    if db: db.close()
@app.before_request
def init_db():
    db=get_db(); db.execute('''CREATE TABLE IF NOT EXISTS inquiries (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL, subject TEXT NOT NULL, message TEXT NOT NULL, division TEXT DEFAULT 'AWADHYA', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)'''); db.commit()
@app.after_request
def headers(response):
    response.headers.setdefault('X-Content-Type-Options','nosniff'); response.headers.setdefault('X-Frame-Options','DENY'); response.headers.setdefault('Referrer-Policy','strict-origin-when-cross-origin'); response.headers.setdefault('Permissions-Policy','camera=(), microphone=(), geolocation=()'); return response
@app.context_processor
def globals_for_templates(): return {'divisions':DIVISIONS, 'now_year':datetime.datetime.now().year}
@app.route('/')
def home(): return render_template('index.html')
@app.route('/about')
def about(): return render_template('about.html')
@app.route('/departments')
def departments(): return render_template('departments.html')
@app.route('/<slug>')
def division_page(slug):
    if slug not in DIVISIONS: return render_template('404.html'),404
    return render_template('division.html', division=DIVISIONS[slug], slug=slug)
@app.route('/departments/<slug>')
def legacy_division(slug):
    if slug not in DIVISIONS: return render_template('404.html'),404
    return redirect(url_for('division_page',slug=slug),301)
@app.route('/projects')
def projects(): return render_template('projects.html', projects=PROJECTS)
@app.route('/projects/<project_id>')
def project_detail(project_id):
    project=PROJECTS.get(project_id)
    if not project: return render_template('404.html'),404
    return render_template('project_detail.html', project=project, project_id=project_id)
@app.route('/services')
def services(): return render_template('services.html', services=SERVICES)
@app.route('/services/<service_id>')
def service_detail(service_id):
    service=SERVICES.get(service_id)
    if not service: return render_template('404.html'),404
    return render_template('service_detail.html', service=service, service_id=service_id)
@app.route('/contact',methods=['GET','POST'])
def contact():
    if request.method=='POST':
        if request.form.get('website','').strip(): flash('Thank you. Your message has been received.','success'); return redirect(url_for('contact'))
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip(); subject=request.form.get('subject','').strip(); message=request.form.get('message','').strip(); division=request.form.get('division','AWADHYA').strip()
        if not all([name,email,subject,message]) or '@' not in email or '.' not in email.rsplit('@',1)[-1]: flash('Please provide valid details in all required fields.','error')
        elif len(name)>100 or len(email)>254 or len(subject)>150 or len(message)>5000: flash('One or more fields exceed the allowed length.','error')
        else:
            db=get_db(); db.execute('INSERT INTO inquiries (name,email,subject,message,division) VALUES (?,?,?,?,?)',(name,email,subject,message,division[:80])); db.commit(); flash('Your inquiry has been submitted. Thank you for contacting AWADHYA.','success'); return redirect(url_for('contact'))
    return render_template('contact.html')
@app.route('/health')
def health(): return {'status':'ok','service':'AWADHYA V4'}
@app.errorhandler(413)
def too_large(error): flash('Your submission is too large.','error'); return redirect(url_for('contact'))
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',10000)))
