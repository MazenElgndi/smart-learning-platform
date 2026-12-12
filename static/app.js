const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
let apiKey = sessionStorage.getItem('memoryHubApiKey') || '';
let currentContext = '';
const labels = {fact:'حقيقة',note:'ملاحظة',preference:'تفضيل',decision:'قرار',project:'مشروع',conversation:'محادثة',task:'مهمة',learning:'تعلم',goal:'هدف',vocabulary:'مفردات',source:'مصدر'};

async function api(path, options={}) {
  const headers = {'Content-Type':'application/json', ...(options.headers||{})};
  if (apiKey) headers['X-API-Key'] = apiKey;
  const response = await fetch(path, {...options, headers});
  if (response.status === 401) {
    apiKey = prompt('أدخل مفتاح API الخاص بـ Memory Hub:') || '';
    if (apiKey) { sessionStorage.setItem('memoryHubApiKey', apiKey); return api(path, options); }
  }
  const data = await response.json().catch(()=>({}));
  if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
  return data;
}
function toast(message) { const el=$('#toast'); el.textContent=message; el.classList.add('show'); setTimeout(()=>el.classList.remove('show'),2600); }
function escapeHtml(value='') { return String(value).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function niceDate(value) { if (!value) return 'غير محدد'; const d=new Date(value); return Number.isNaN(d.getTime())?value:d.toLocaleString('ar-EG',{dateStyle:'medium',timeStyle:'short'}); }
function tagsHtml(tags=[]) { return tags.map(t=>`<span class="tag">${escapeHtml(t)}</span>`).join(''); }
function empty(text) { return `<div class="empty">${escapeHtml(text)}</div>`; }

function switchView(view) {
  $$('.nav-item').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
  $$('.view').forEach(s=>s.classList.toggle('active',s.id===`view-${view}`));
  const titles={overview:'نظرة عامة',memories:'الذكريات',review:'مراجعة الكلمات',context:'استرجاع السياق',notion:'ربط Notion'};
  $('#page-title').textContent=titles[view]||'Memory Hub';
  if(view==='memories') loadMemories();
  if(view==='review') loadWords();
}

async function loadStats() {
  const s=await api('/api/stats');
  $('#stat-memories').textContent=s.memories; $('#stat-words').textContent=s.active_words;
  $('#stat-due').textContent=s.due_reviews; $('#stat-mastered').textContent=s.mastered_words;
}
function memoryCard(m, compact=false) {
  const content=escapeHtml(m.content.length>350?m.content.slice(0,350)+'…':m.content);
  return `<article class="${compact?'memory-row':'memory-card'}">
    <div class="${compact?'':'memory-card-top'}"><div><h${compact?'4':'3'}>${m.pinned?'★ ':''}${escapeHtml(m.title)}</h${compact?'4':'3'}><p>${content}</p></div>
    ${compact?`<span class="pill">${escapeHtml(labels[m.memory_type]||m.memory_type)}</span>`:`<div class="card-actions"><button class="icon-btn" title="تعديل" onclick="editMemory('${m.id}')">✎</button><button class="icon-btn" title="${m.pinned?'إلغاء التثبيت':'تثبيت'}" onclick="togglePin('${m.id}',${!m.pinned})">${m.pinned?'★':'☆'}</button><button class="icon-btn" title="أرشفة" onclick="archiveMemory('${m.id}')">⌑</button><button class="icon-btn" title="حذف" onclick="removeMemory('${m.id}')">×</button></div>`}</div>
    ${compact?'':`<div class="memory-tags"><span class="pill">${escapeHtml(labels[m.memory_type]||m.memory_type)}</span>${tagsHtml(m.tags)}<span class="tag">${niceDate(m.updated_at)}</span></div>`}
  </article>`;
}
async function loadRecent() {
  const data=await api('/api/memories?limit=5');
  $('#recent-memories').innerHTML=data.length?data.map(m=>memoryCard(m,true)).join(''):empty('لسه مفيش ذكريات. أضف أول معلومة مهمة لك.');
}
async function loadMemories() {
  const q=$('#memory-search').value.trim(), type=$('#memory-filter').value;
  const params=new URLSearchParams({limit:'150'}); if(q)params.set('q',q); if(type)params.set('memory_type',type);
  const data=await api('/api/memories?'+params.toString());
  $('#all-memories').innerHTML=data.length?data.map(m=>memoryCard(m)).join(''):empty('لا توجد ذكريات مطابقة.');
}
window.togglePin=async(id,pinned)=>{try{await api(`/api/memories/${id}`,{method:'PATCH',body:JSON.stringify({pinned})});await refreshAll();toast(pinned?'تم تثبيت الذاكرة':'تم إلغاء التثبيت');}catch(e){toast(e.message)}};
window.archiveMemory=async(id)=>{try{await api(`/api/memories/${id}`,{method:'PATCH',body:JSON.stringify({archived:true})});await refreshAll();toast('تمت أرشفة الذاكرة');}catch(e){toast(e.message)}};
window.removeMemory=async(id)=>{if(!confirm('متأكد أنك تريد حذف هذه الذاكرة نهائيًا؟'))return;try{await api(`/api/memories/${id}`,{method:'DELETE'});await refreshAll();toast('تم حذف الذاكرة');}catch(e){toast(e.message)}};

function wordCard(w) {
  const status=w.mastered?'<span class="pill">متقنة</span>':`<span class="pill">${niceDate(w.next_review_at)}</span>`;
  return `<article class="review-card"><div class="memory-card-top"><div><h3>${escapeHtml(w.word)}</h3><div class="translation">${escapeHtml(w.translation||w.language)} • ${escapeHtml(w.language)}</div></div>${status}</div>
    ${w.example?`<div class="example">${escapeHtml(w.example)}</div>`:''}${w.notes?`<p class="translation">${escapeHtml(w.notes)}</p>`:''}
    ${!w.mastered?`<div class="grade-row">${[1,2,3,4,5].map(g=>`<button class="grade-btn" onclick="gradeWord('${w.id}',${g})" title="تقييم ${g}">${g}</button>`).join('')}</div>`:''}
  </article>`;
}
window.gradeWord=async(id,grade)=>{try{const result=await api(`/api/vocabulary/${id}/review`,{method:'POST',body:JSON.stringify({grade})});toast(result.mastered?'ممتاز! الكلمة وصلت لمرحلة الإتقان.':`تم تسجيل التقييم ${grade} وجدولة المراجعة التالية.`);await loadWords();await loadStats();}catch(e){toast(e.message)}};
window.showHistory=async(id)=>{try{const events=await api(`/api/vocabulary/${id}/history`);$('#history-title').textContent='سجل مراجعات الكلمة';$('#history-content').innerHTML=events.length?events.map(e=>`<div class="history-row"><strong>التقييم ${e.grade}/5</strong><span>${niceDate(e.reviewed_at)}</span><small>الفاصل: ${Number(e.gap_hours).toFixed(2)} ساعة ${e.mastered?'• إتقان':''}</small></div>`).join(''):empty('لا توجد مراجعات مسجلة لهذه الكلمة.');$('#history-dialog').showModal();}catch(e){toast(e.message)}};
window.deleteWord=async(id)=>{if(!confirm('حذف هذه الكلمة وسجل مراجعاتها؟'))return;try{await api(`/api/vocabulary/${id}`,{method:'DELETE'});await loadWords();await loadStats();toast('تم حذف الكلمة');}catch(e){toast(e.message)}};
window.editMemory=async(id)=>{try{const m=await api(`/api/memories/${id}`);const f=$('#memory-form');f.elements.id.value=m.id;f.elements.title.value=m.title;f.elements.content.value=m.content;f.elements.memory_type.value=m.memory_type;f.elements.importance.value=m.importance;f.elements.tags.value=(m.tags||[]).join(', ');f.elements.pinned.checked=m.pinned;$('#memory-dialog-title').textContent='تعديل ذاكرة';$('#memory-dialog').showModal();}catch(e){toast(e.message)}};

async function loadWords() {
  const [due,all]=await Promise.all([api('/api/review/due?limit=100'),api('/api/vocabulary?include_mastered=true&limit=300')]);
  $('#due-count').textContent=`${due.length} كلمة`;
  $('#due-words').innerHTML=due.length?due.map(wordCard).join(''):empty('مفيش مراجعات مستحقة حاليًا. أحسنت!');
  $('#overview-due').innerHTML=due.length?due.slice(0,4).map(w=>`<div class="due-row"><div><h4>${escapeHtml(w.word)}</h4><p>${escapeHtml(w.translation||w.language)}</p></div><span class="pill">مستحقة</span></div>`).join(''):empty('أنت مخلص مراجعاتك حاليًا.');
  $('#all-words').innerHTML=all.length?`<div class="word-line header"><span>الكلمة</span><span>اللغة</span><span>موعد المراجعة</span><span>الحالة</span><span>إجراءات</span></div>`+all.map(w=>`<div class="word-line"><strong>${escapeHtml(w.word)}</strong><span>${escapeHtml(w.language)}</span><span>${w.mastered?'—':niceDate(w.next_review_at)}</span><span class="word-status">${w.mastered?'متقنة':`${w.review_count} مراجعة`}</span><span><button class="text-btn" onclick="showHistory('${w.id}')">السجل</button><button class="text-btn" onclick="deleteWord('${w.id}')">حذف</button></span></div>`).join(''):empty('لم تضف كلمات حتى الآن.');
}
async function refreshAll(){await Promise.all([loadStats(),loadRecent()]);if($('#view-memories').classList.contains('active'))await loadMemories();if($('#view-review').classList.contains('active'))await loadWords();}

$('#memory-form').addEventListener('submit',async e=>{
  e.preventDefault();const f=new FormData(e.currentTarget);const id=f.get('id');const payload={title:f.get('title'),content:f.get('content'),memory_type:f.get('memory_type'),importance:Number(f.get('importance')),tags:String(f.get('tags')||'').split(',').map(x=>x.trim()).filter(Boolean),pinned:f.get('pinned')==='on'};
  try{await api(id?`/api/memories/${id}`:'/api/memories',{method:id?'PATCH':'POST',body:JSON.stringify(payload)});e.currentTarget.reset();$('#memory-dialog-title').textContent='إضافة ذاكرة';$('#memory-dialog').close();await refreshAll();toast(id?'تم تحديث الذاكرة':'تم حفظ الذاكرة بنجاح');}catch(err){toast(err.message)}
});
$('#word-form').addEventListener('submit',async e=>{
  e.preventDefault();const f=new FormData(e.currentTarget);const payload={word:f.get('word'),language:f.get('language'),translation:f.get('translation'),example:f.get('example'),notes:f.get('notes'),tags:String(f.get('tags')||'').split(',').map(x=>x.trim()).filter(Boolean)};
  try{await api('/api/vocabulary',{method:'POST',body:JSON.stringify(payload)});e.currentTarget.reset();$('#word-dialog').close();await loadWords();await loadStats();toast('تمت إضافة الكلمة. أول مراجعة بعد ساعة.');}catch(err){toast(err.message)}
});
$('#build-context').addEventListener('click',async()=>{const query=$('#context-query').value.trim();if(!query){toast('اكتب موضوعًا أو سؤالًا أولًا');return;}try{const result=await api('/api/context',{method:'POST',body:JSON.stringify({query,limit:Number($('#context-limit').value)})});currentContext=result.context;$('#context-output').textContent=currentContext||'لم يتم العثور على ذكريات مناسبة.';$('#context-count').textContent=`تم استرجاع ${result.count} ذكريات`;$('#copy-context').disabled=!currentContext;}catch(e){toast(e.message)}});
$('#copy-context').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(currentContext);toast('تم نسخ السياق');}catch(e){toast('تعذر النسخ من المتصفح')}});
$('#export-btn').addEventListener('click',async()=>{try{const data=await api('/api/backup/export');const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`memory-hub-backup-${new Date().toISOString().slice(0,10)}.json`;a.click();URL.revokeObjectURL(url);toast('تم تصدير النسخة الاحتياطية');}catch(e){toast(e.message)}});

async function loadNotionStatus() {
  try {
    const s=await api('/api/notion/status');
    $('#notion-configured').textContent=s.configured?'مُعدّ':'غير مُعدّ';
    $('#notion-config-message').textContent=s.message;
    $('#notion-source-id').textContent=s.data_source_id ? s.data_source_id.slice(0,8)+'…'+s.data_source_id.slice(-5) : '—';
    $('#notion-source-id').title=s.data_source_id||'';
    $('#notion-api-version').textContent=s.api_version||'—';
    $('#notion-connection-badge').textContent=s.configured?'المفتاح موجود':'يحتاج إعداد';
    $('#notion-connection-badge').className='pill '+(s.configured?'good':'warning');
  } catch(e) {
    $('#notion-connection-badge').textContent='تعذر قراءة الحالة';
    toast(e.message);
  }
}
function renderNotionResult(result) {
  const c=result.counts||{};
  const labels=[['scanned','تم فحصها'],['started','ستبدأ المراجعة'],['graded','تم تقييمها'],['mastered','وصلت للإتقان'],['skipped_not_due','تقييمات قبل موعدها'],['skipped_ungraded','بانتظار التقييم'],['invalid_multiple_scores','أكثر من درجة محددة'],['errors','أخطاء']];
  const summary=labels.map(([k,l])=>'<div class="notion-count"><strong>'+Number(c[k]||0)+'</strong><span>'+l+'</span></div>').join('');
  const rows=(result.actions||[]).map(a=>'<div class="notion-action-row"><strong>'+escapeHtml(a.word||a.page_id||'—')+'</strong><span>'+escapeHtml(a.action)+'</span><small>'+(a.grade?'Grade '+a.grade:'')+(a.next_review?' • '+niceDate(a.next_review):'')+(a.reason?' • '+escapeHtml(a.reason):'')+'</small></div>').join('');
  return '<div class="notion-counts">'+summary+'</div><div class="notion-action-list">'+(rows||'<div class="empty">لا توجد تغييرات مطلوبة.</div>')+'</div>';
}
$('#notion-test-btn').addEventListener('click',async()=>{
  const btn=$('#notion-test-btn');btn.disabled=true;btn.textContent='جارٍ اختبار Notion…';
  try{
    const result=await api('/api/notion/test',{method:'POST',body:JSON.stringify({verify_write:true})});
    $('#notion-test-result').textContent=result.write_test==='passed'?'ناجح':'قراءة فقط';
    $('#notion-test-output').className='notion-output';
    $('#notion-test-output').innerHTML='<strong>اتصال ناجح بقاعدة '+escapeHtml(result.data_source_title||'Vocabulary SRS')+'</strong><p>تمت قراءة '+result.pages_read+' صفوف، ونجح اختبار الكتابة وإعادة القراءة على الكلمة: <strong>'+escapeHtml(result.write_test_page||'—')+'</strong>.</p><small>'+escapeHtml(result.write_test_note||'')+'</small>';
    $('#notion-connection-badge').textContent='متصل';
    $('#notion-connection-badge').className='pill good';
    toast('تم التحقق من القراءة والكتابة مع Notion');
  }catch(e){
    $('#notion-test-result').textContent='فشل';
    $('#notion-test-output').className='notion-output error';
    $('#notion-test-output').textContent=e.message;
    toast('فشل اختبار Notion');
  }finally{btn.disabled=false;btn.textContent='اختبار القراءة والكتابة';}
});
async function runNotionSync(dryRun) {
  const btn=dryRun?$('#notion-preview-btn'):$('#notion-apply-btn');
  btn.disabled=true;btn.textContent=dryRun?'جارٍ إنشاء المعاينة…':'جارٍ تطبيق التغييرات…';
  try{
    const result=await api('/api/notion/sync',{method:'POST',body:JSON.stringify({dry_run:dryRun})});
    $('#notion-sync-output').className='notion-output';
    $('#notion-sync-output').innerHTML=renderNotionResult(result);
    if(!dryRun){toast('اكتملت مزامنة Notion');$('#notion-test-result').textContent='تمت المزامنة';}
    else toast('تم تجهيز معاينة دون تعديل Notion');
  }catch(e){
    $('#notion-sync-output').className='notion-output error';
    $('#notion-sync-output').textContent=e.message;
    toast('تعذرت المزامنة');
  }finally{
    btn.disabled=false;btn.textContent=dryRun?'1. معاينة دون تعديل':'2. تطبيق المزامنة على Notion';
  }
}
$('#notion-preview-btn').addEventListener('click',()=>runNotionSync(true));
$('#notion-apply-btn').addEventListener('click',()=>{
  if(!confirm('سيتم تحديث الكلمات المعلّمة Start Memorizing وجدولة الدرجات المستحقة داخل Notion. هل تريد المتابعة؟'))return;
  runNotionSync(false);
});

$('#memory-search').addEventListener('input',()=>{clearTimeout(window.searchTimer);window.searchTimer=setTimeout(()=>loadMemories().catch(e=>toast(e.message)),220)});
$('#memory-filter').addEventListener('change',()=>loadMemories().catch(e=>toast(e.message)));
$$('.nav-item').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));
$$('[data-goto]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.goto)));
$('#quick-add').addEventListener('click',()=>{const f=$('#memory-form');f.reset();f.elements.id.value='';$('#memory-dialog-title').textContent='إضافة ذاكرة';$('#memory-dialog').showModal();});
$('#add-word-open').addEventListener('click',()=>$('#word-dialog').showModal());
$$('[data-close]').forEach(b=>b.addEventListener('click',()=>$('#'+b.dataset.close).close()));

(async()=>{try{await api('/api/health');await refreshAll();}catch(e){toast(`تعذر الاتصال بالخادم: ${e.message}`)}})();
