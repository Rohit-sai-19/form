"use client";
import { useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";
type Profile = {id:number;name:string;email?:string|null;phone?:string|null;location?:string|null;bio?:string|null;linkedin_url?:string|null;website_url?:string|null};
type Company = {id:number;name:string;website?:string|null;industry?:string|null;stage?:string|null;description?:string|null};
type Doc = {id:number;filename:string;content_type:string;size_bytes:number;status:string;created_at:string};
type Fact = {id:number;key:string;value:string;source:string;confidence:number;source_document_id?:number|null};
type Summary = {profiles:number;companies:number;documents:number;facts:number};

export default function Home(){
 const [profiles,setProfiles]=useState<Profile[]>([]),[companies,setCompanies]=useState<Company[]>([]),[docs,setDocs]=useState<Doc[]>([]),[facts,setFacts]=useState<Fact[]>([]);
 const [summary,setSummary]=useState<Summary>({profiles:0,companies:0,documents:0,facts:0});
 const [profile,setProfile]=useState({name:"",email:"",phone:"",location:"",bio:"",linkedin_url:""});
 const [company,setCompany]=useState({name:"",website:"",industry:"",stage:"",description:""});
 const [fact,setFact]=useState({key:"",value:""});
 const [file,setFile]=useState<File|null>(null),[message,setMessage]=useState(""),[busy,setBusy]=useState(false);
 async function request(path:string,options?:RequestInit){const res=await fetch(`${API}${path}`,options);const data=await res.json().catch(()=>({detail:"Unexpected server response"}));if(!res.ok)throw new Error(data.detail||`Request failed (${res.status})`);return data;}
 async function refresh(){try{const [p,c,d,f,s]=await Promise.all([request("/profiles"),request("/companies"),request("/documents"),request("/profile-facts"),request("/knowledge/summary")]);setProfiles(p);setCompanies(c);setDocs(d);setFacts(f);setSummary(s);}catch(e){setMessage(e instanceof Error?e.message:"Could not load API data");}}
 useEffect(()=>{refresh();},[]);
 async function submitProfile(e:React.FormEvent){e.preventDefault();setBusy(true);setMessage("");try{await request("/profiles",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(profile)});setProfile({name:"",email:"",phone:"",location:"",bio:"",linkedin_url:""});setMessage("Founder profile saved.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Could not save profile");}finally{setBusy(false);}}
 async function submitCompany(e:React.FormEvent){e.preventDefault();setBusy(true);setMessage("");try{await request("/companies",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(company)});setCompany({name:"",website:"",industry:"",stage:"",description:""});setMessage("Company profile saved.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Could not save company");}finally{setBusy(false);}}
 async function upload(e:React.FormEvent){e.preventDefault();if(!file)return;setBusy(true);setMessage("");try{const fd=new FormData();fd.append("file",file);await request("/documents",{method:"POST",body:fd});setFile(null);setMessage("Document uploaded and text extraction completed where supported.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Upload failed");}finally{setBusy(false);}}
 async function submitFact(e:React.FormEvent){e.preventDefault();setBusy(true);setMessage("");try{await request("/profile-facts",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...fact,source:"USER_ENTERED",confidence:1})});setFact({key:"",value:""});setMessage("Knowledge fact saved.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Could not save fact");}finally{setBusy(false);}}
 async function deleteDoc(id:number){if(!confirm("Delete this document and its extracted text?"))return;try{await request(`/documents/${id}`,{method:"DELETE"});setMessage("Document deleted.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Delete failed");}}
 return <main className="shell">
  <header className="top"><div><div className="small muted">UNIVERSAL APPLICATION AGENT / PHASE 2</div><h1>Founder Knowledge Workspace</h1><div className="muted">Keep verified founder, company and document information in one place.</div></div><div className="row"><span className="pill">Local development</span><a href="http://127.0.0.1:8000/docs" target="_blank">API docs ↗</a></div></header>
  {message&&<div className={`notice ${/error|failed|not found|exceeds|unsupported/i.test(message)?"error":""}`}>{message}</div>}
  <section className="stats">
   <div className="stat"><span className="muted small">Founder profiles</span><strong>{summary.profiles}</strong></div><div className="stat"><span className="muted small">Companies</span><strong>{summary.companies}</strong></div><div className="stat"><span className="muted small">Documents</span><strong>{summary.documents}</strong></div><div className="stat"><span className="muted small">Knowledge facts</span><strong>{summary.facts}</strong></div>
  </section>
  <section className="grid">
   <div className="card"><h2>Founder profile</h2><p className="muted small">Personal and professional details used to answer application questions.</p><form onSubmit={submitProfile}>
    <div className="field"><label>Full name *</label><input required value={profile.name} onChange={e=>setProfile({...profile,name:e.target.value})}/></div>
    <div className="field"><label>Email</label><input type="email" value={profile.email} onChange={e=>setProfile({...profile,email:e.target.value})}/></div>
    <div className="field"><label>Phone</label><input value={profile.phone} onChange={e=>setProfile({...profile,phone:e.target.value})}/></div>
    <div className="field"><label>Location</label><input value={profile.location} onChange={e=>setProfile({...profile,location:e.target.value})}/></div>
    <div className="field"><label>LinkedIn URL</label><input value={profile.linkedin_url} onChange={e=>setProfile({...profile,linkedin_url:e.target.value})}/></div>
    <div className="field"><label>Short biography</label><textarea value={profile.bio} onChange={e=>setProfile({...profile,bio:e.target.value})}/></div>
    <button className="btn" disabled={busy}>Save founder profile</button></form>
    <h2 style={{marginTop:22}}>Saved founders</h2>{profiles.length?profiles.map(p=><div className="item" key={p.id}><b>{p.name}</b><div className="muted small">{p.email||"No email"} · {p.location||"Location not set"}</div></div>):<div className="empty">No profiles saved yet.</div>}
   </div>
   <div className="card"><h2>Company profile</h2><p className="muted small">Business details for accelerator, VC, grant and other applications.</p><form onSubmit={submitCompany}>
    <div className="field"><label>Company name *</label><input required value={company.name} onChange={e=>setCompany({...company,name:e.target.value})}/></div>
    <div className="field"><label>Website</label><input value={company.website} onChange={e=>setCompany({...company,website:e.target.value})}/></div>
    <div className="field"><label>Industry</label><input value={company.industry} onChange={e=>setCompany({...company,industry:e.target.value})}/></div>
    <div className="field"><label>Stage</label><select value={company.stage} onChange={e=>setCompany({...company,stage:e.target.value})}><option value="">Select stage</option><option>Idea</option><option>Pre-seed</option><option>Seed</option><option>Series A</option><option>Bootstrapped</option><option>Other</option></select></div>
    <div className="field"><label>Company description</label><textarea value={company.description} onChange={e=>setCompany({...company,description:e.target.value})}/></div>
    <button className="btn" disabled={busy}>Save company</button></form>
    <h2 style={{marginTop:22}}>Saved companies</h2>{companies.length?companies.map(c=><div className="item" key={c.id}><b>{c.name}</b><div className="muted small">{c.industry||"Industry not set"} · {c.stage||"Stage not set"}</div></div>):<div className="empty">No companies saved yet.</div>}
   </div>
   <div className="card"><h2>Document library</h2><p className="muted small">Upload PDF, DOCX or TXT files (maximum 20 MB each). Extracted text is stored for later answer generation.</p><form onSubmit={upload}>
    <div className="field"><label>Choose a document</label><input type="file" accept=".pdf,.docx,.txt" onChange={e=>setFile(e.target.files?.[0]||null)} required/></div>
    <button className="btn" disabled={busy||!file}>Upload and extract text</button></form>
    <h2 style={{marginTop:22}}>Uploaded documents</h2>{docs.length?docs.map(d=><div className="item" key={d.id}><div className="row" style={{justifyContent:"space-between"}}><b>{d.filename}</b><button className="btn secondary small" onClick={()=>deleteDoc(d.id)}>Delete</button></div><div className="muted small">{d.status} · {(d.size_bytes/1024).toFixed(1)} KB · ID {d.id}</div></div>):<div className="empty">No documents uploaded yet.</div>}
   </div>
   <div className="card"><h2>Knowledge facts</h2><p className="muted small">Add verified facts with their source. Later phases will use these as evidence for generated answers.</p><form onSubmit={submitFact}>
    <div className="field"><label>Fact / field name *</label><input required placeholder="e.g. monthly_revenue" value={fact.key} onChange={e=>setFact({...fact,key:e.target.value})}/></div>
    <div className="field"><label>Value *</label><textarea required placeholder="Enter the verified value" value={fact.value} onChange={e=>setFact({...fact,value:e.target.value})}/></div>
    <button className="btn" disabled={busy}>Save knowledge fact</button></form>
    <h2 style={{marginTop:22}}>Saved facts</h2>{facts.length?facts.map(f=><div className="item" key={f.id}><b>{f.key}</b><div>{f.value}</div><div className="muted small">Source: {f.source} · Confidence: {(f.confidence*100).toFixed(0)}% {f.source_document_id?`· Document ${f.source_document_id}`:""}</div></div>):<div className="empty">No facts saved yet.</div>}
   </div>
  </section>
  <p className="muted small" style={{marginTop:22}}>Phase 2 stores structured information and extracts document text. It does not submit applications or generate AI answers yet.</p>
 </main>;
}
