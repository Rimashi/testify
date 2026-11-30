$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (!['teacher', 'admin'].includes(user.role)) return location.replace('/');
  let groups = [], busy = false, renameId = null, dragged = null;
  const panes = [{id:null, rows:[], version:0}, {id:null, rows:[], version:0}];
  const esc = bpEscape;
  for (let i=0; i<2; i++) $('#group-board').append(`<section class="teacher-section group-panel" data-pane="${i}"><label class="label" for="group-${i}">${i ? 'Куда перевести' : 'Откуда перевести'}</label><select class="select" id="group-${i}" aria-label="Группа"></select><div class="section-head"><button class="btn btn--outline btn--small" data-rename="${i}">Переименовать</button><button class="btn btn--outline btn--small" data-delete="${i}">Удалить группу</button></div><input class="input" id="search-${i}" placeholder="Поиск по ФИО или почте" aria-label="Поиск студентов"><p class="muted small group-count" id="count-${i}"></p><div class="group-members" id="members-${i}" aria-label="Студенты группы" aria-live="polite"></div></section>`);
  const groupId = v => v === '' ? null : Number(v);
  function render(i) {
    const pane=panes[i], words=$(`#search-${i}`).val().trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const rows=pane.rows.filter(s => words.every(w => `${s.full_name} ${s.email}`.toLocaleLowerCase().includes(w)));
    $(`#count-${i}`).text(`Показано ${rows.length} из ${pane.rows.length}`);
    const root=$(`#members-${i}`).empty();
    for(const s of rows) root.append(`<article class="group-member" draggable="${!busy}" data-user="${s.id}" data-source="${i}"><div><strong>${esc(s.full_name)}</strong><span>${esc(s.email)}${s.is_active === false ? ' · неактивен' : ''}</span></div><button class="btn btn--outline btn--small" data-move="${s.id}" data-source="${i}" ${busy || pane.id===panes[1-i].id ? 'disabled' : ''}>Перевести ${i ? '←' : '→'}</button></article>`);
    if(!rows.length) root.append('<div class="empty-state">Студенты не найдены</div>');
    $(`[data-rename="${i}"], [data-delete="${i}"]`).prop('disabled',busy || pane.id===null);
  }
  async function loadPane(i) {
    const pane=panes[i], version=++pane.version, id=pane.id;
    pane.rows=[]; $(`#members-${i}`).text('Загрузка…');
    try {
      const rows=await bpApi('GET',id===null ? '/api/groups/students/unassigned' : `/api/groups/${id}/students`);
      if(version!==pane.version) return;
      pane.rows=rows; render(i);
    } catch(e) {if(version===pane.version) $(`#members-${i}`).text(e.message);}
  }
  async function reload(initial=false) {
    groups=await bpApi('GET','/api/groups/managed');
    $('#groups-summary').text(`Доступно групп: ${groups.length}`);
    panes.forEach((pane,i)=>{
      if(initial) pane.id=groups[i]?.id ?? null;
      if(pane.id!==null && !groups.some(g=>g.id===pane.id)) pane.id=null;
      const select=$(`#group-${i}`).empty().append('<option value="">Без группы</option>');
      groups.forEach(g=>select.append(`<option value="${g.id}">${esc(g.name)}</option>`));
      select.val(pane.id ?? '').trigger('bp:refresh');
    });
    await Promise.all(panes.map((_,i)=>loadPane(i)));
  }
  async function move(uid, source, target) {
    if(busy || source===target || panes[source].id===panes[target].id) return;
    if(!panes[source].rows.some(s=>s.id===uid)) return;
    busy=true; $('.group-panel select, #reload-groups').prop('disabled',true); panes.forEach((_,i)=>render(i));
    try {
      await bpApi('POST','/api/groups/students/move',{user_id:uid,source_group_id:panes[source].id,target_group_id:panes[target].id});
      bpToast('Студент переведён');
    } catch(e) {bpToast(e.message);}
    finally {await Promise.all(panes.map((_,i)=>loadPane(i))); busy=false; $('.group-panel select, #reload-groups').prop('disabled',false); panes.forEach((_,i)=>render(i));}
  }
  $('.group-panel select').on('change',async function(){const i=Number($(this).closest('[data-pane]').data('pane'));panes[i].id=groupId(this.value);await loadPane(i);render(1-i);});
  $('.group-panel input').on('input',function(){render(Number($(this).closest('[data-pane]').data('pane')));});
  $(document).on('click','[data-move]',function(){const source=Number($(this).data('source'));move(Number($(this).data('move')),source,1-source);});
  $(document).on('dragstart','.group-member',function(e){if(busy){e.preventDefault();return;}dragged={uid:Number($(this).data('user')),source:Number($(this).data('source'))};e.originalEvent.dataTransfer.setData('text/plain',String(dragged.uid));e.originalEvent.dataTransfer.effectAllowed='move';});
  $('.group-members').on('dragover',function(e){if(!dragged || busy)return;e.preventDefault();$(this).addClass('is-over');}).on('dragleave',function(){$(this).removeClass('is-over');}).on('drop',function(e){e.preventDefault();$('.group-members').removeClass('is-over');if(dragged)move(dragged.uid,dragged.source,Number($(this).closest('[data-pane]').data('pane')));dragged=null;});
  $(document).on('dragend',()=>{dragged=null;$('.group-members').removeClass('is-over');});
  $('[data-rename]').on('click',function(){renameId=panes[Number($(this).data('rename'))].id;$('#group-name').val(groups.find(g=>g.id===renameId)?.name || '');bpOpenModal('#rename-modal');$('#group-name').trigger('focus');});
  $('#rename-form').on('submit',async function(e){e.preventDefault();const button=$(this).find('button').prop('disabled',true);try{await bpApi('PATCH',`/api/groups/${renameId}`,{name:$('#group-name').val().trim()});bpCloseModal('#rename-modal');await reload();bpToast('Название сохранено');}catch(e){bpToast(e.message);}finally{button.prop('disabled',false);}});
  $('[data-delete]').on('click',async function(){const id=panes[Number($(this).data('delete'))].id;if(!confirm('Удалить группу из активных списков? Студентов нужно предварительно перевести. История тестов и результатов сохранится.'))return;$(this).prop('disabled',true);try{await bpApi('DELETE',`/api/groups/${id}`);await reload();bpToast('Группа удалена');}catch(e){bpToast(e.message);}finally{panes.forEach((_,i)=>render(i));}});
  $('#reload-groups').on('click',()=>reload().catch(e=>bpToast(e.message)));
  try {await reload(true);}catch(e){$('#groups-summary').text(e.message);}
});
