const systemState={group:'light',focus:'',presence:false,biodynamic:false,humidity:45,ventilation:false,floor:false,music:false,volume:35,leak:false,smoke:false,gas:false,armed:false,locked:true,gate:false,window:false,irrigation:false,robot:false,tariff:false};
Object.assign(systemState,{motion:false,camera:false,view:'entry',solar:70,battery:true,washer:false,track:0,lastLight:75,voiceNote:'',audioError:false});
const systemCopy={
 uk:{groups:['Світло','Клімат','Музика','Безпека','Приводи','Побут','Енергія','Моніторинг','Голос'],map:'Стан систем',presence:'Імітація присутності',biodynamic:'Біодинамічне світло',humidity:'Вологість',ventilation:'Посилена вентиляція',floor:'Тепла підлога',music:'Мультирум',volume:'Гучність',leak:'Симуляція протікання',smoke:'Симуляція диму',gas:'Симуляція витоку газу',armed:'Охорона периметра',locked:'Замок вхідних дверей',gate:'Ворота',window:'Провітрювання вікном',irrigation:'Автополив',robot:'Робот-пилосос',tariff:'Перенесення споживання на ніч',alloff:'Вимкнути все й увімкнути охорону',on:'Увімкнено',off:'Вимкнено',open:'Відкрито',closed:'Закрито',lockedState:'Замкнено',unlocked:'Відімкнено',valve:'Вода перекрита',gasOff:'Газ перекрито · сповіщення',normal:'Датчики в нормі',alarm:'Виявлено дим · сповіщення',demo:'Демонстрація · без підключення до обладнання',labels:['Світло','Клімат','Медіа','Вода','Доступ','Двір','Прибирання'],status:'Активні системи',idle:'Налаштування застосовано',robotRun:'Прибирання триває',watering:'Полив активний',night:'Побутові задачі заплановано на ніч'},
 en:{groups:['Lighting','Climate','Music','Security','Drives','Home','Solar','Monitor','Voice'],map:'System status',presence:'Presence simulation',biodynamic:'Biodynamic lighting',humidity:'Humidity',ventilation:'Boost ventilation',floor:'Underfloor heating',music:'Multiroom audio',volume:'Volume',leak:'Simulate a water leak',smoke:'Simulate smoke',gas:'Simulate a gas leak',armed:'Perimeter security',locked:'Entrance door lock',gate:'Gate',window:'Window ventilation',irrigation:'Lawn irrigation',robot:'Robot vacuum',tariff:'Shift consumption to night',alloff:'All off and arm security',on:'On',off:'Off',open:'Open',closed:'Closed',lockedState:'Locked',unlocked:'Unlocked',valve:'Water shut off',gasOff:'Gas shut off · notification',normal:'Sensors normal',alarm:'Smoke detected · notification',demo:'Demonstration · no connected equipment',labels:['Light','Climate','Media','Water','Access','Garden','Cleaning'],status:'Active systems',idle:'Settings applied',robotRun:'Cleaning in progress',watering:'Irrigation active',night:'Household tasks scheduled for night'}
};

const systemDefaults={...systemState};
const systemGroups=['light','climate','media','security','drives','home','solar','monitor','voice'];
const demoText=(uk,en)=>locale==='uk'?uk:en;
const commandList={
 uk:['Увімкни світло','Вимкни світло','Закрий штори','Відкрий штори','Увімкни вечірній режим','Увімкни охорону'],
 en:['Lights on','Lights off','Close the curtains','Open the curtains','Evening mode','Arm security']
};
Object.assign(systemCopy.uk,{
 motion:'Імітувати рух',camera:'Камери',washer:'Пральна машина',battery:'Акумулятор',
 solar:'Інтенсивність сонця',entry:'Вхід',kitchen:'Кухня',house:'Двір',power:'Освітлення',
 tracks:['Ранкове світло','Тихий сад','Сутінки'],film:'Демо камери',generation:'Генерація',load:'Споживання',
 charge:'Заряджання',discharge:'Від батареї',grid:'З мережі',export:'У мережу',unit:'кВт',
 listening:'Слухаю…',unavailable:'Голосове введення недоступне. Виберіть команду нижче.',
 unknown:'Команду не розпізнано. Спробуйте ще раз.',alert:'Датчик зафіксував рух біля входу',
 demo:'Демо · без підключення до обладнання',monitor:'Стан будинку',voice:'Голосове керування'
});
Object.assign(systemCopy.en,{
 motion:'Simulate motion',camera:'Cameras',washer:'Washing machine',battery:'Battery',
 solar:'Sunlight intensity',entry:'Entrance',kitchen:'Kitchen',house:'Garden',power:'Lights',
 tracks:['Morning light','Quiet garden','Dusk'],film:'Camera demo',generation:'Solar output',load:'Consumption',
 charge:'Charging',discharge:'From battery',grid:'Grid import',export:'Grid export',unit:'kW',
 listening:'Listening…',unavailable:'Voice input is unavailable. Choose a command below.',
 unknown:'Command not recognised. Please try again.',alert:'Motion detected at the entrance',
 demo:'Demo · no connected devices',monitor:'Home status',voice:'Voice control'
});

function toggleRow(key){
 const t=systemCopy[locale];
 return `<div class="system-toggle-row"><span>${t[key]}</span><button type="button" data-system="${key}" aria-label="${t[key]}" aria-pressed="false"></button></div>`;
}
function rangeRow(key,min,max){
 const t=systemCopy[locale];
 return `<label class="range-label" for="system-${key}">${t[key]}<output data-system-output="${key}" for="system-${key}"></output></label>
 <input type="range" id="system-${key}" aria-label="${t[key]}" data-system-range="${key}" min="${min}" max="${max}" value="${systemState[key]}">`;
}
function automationPanelHTML(ui){
 const t=systemCopy[locale],tr=demoText;
 const tabs=(keys,labels,attr)=>keys.map((key,i)=>`<button type="button" data-${attr}="${key}" aria-pressed="false">${labels[i]}</button>`).join('');
 return `<div class="automation-heading">
   <div><span class="system-demo">${t.demo}</span><h3 class="preset-name"></h3></div>
   <button type="button" class="home-fold" aria-expanded="true" aria-controls="system-console" aria-label="${t.map}"></button>
 </div>
 <div id="system-console">
 <div class="preset-tabs" role="group" aria-label="${ui.preset}">${tabs([0,1,2,3],ui.presets,'preset')}</div>
 <div class="scene-preview"><div class="scene-photo" role="img"></div></div>
 <div class="system-group-tabs" role="group" aria-label="${t.map}">${tabs(systemGroups,t.groups,'system-group')}</div>
 <section data-system-section="light">
  <div class="room-light"><div>
   <label for="light-control">${tr('Яскравість','Brightness')}</label>
   <output id="light-output" for="light-control"></output>
   <button type="button" class="room-power" role="switch" aria-checked="true">${t.power}</button>
  </div>
  <div class="room-meter"><span aria-hidden="true"></span>
   <input id="light-control" aria-label="${ui.light}" data-control="light" type="range" min="0" max="100" aria-orientation="vertical" value="${automation.light}">
  </div></div>
  ${toggleRow('presence')}${toggleRow('biodynamic')}
 </section>
 <section data-system-section="climate">
  <label class="room-target" for="climate-control">${ui.climate}</label>
  <div class="room-heat">
   <button type="button" aria-label="${tr('Знизити температуру','Lower temperature')}" data-step="-1">−</button>
   <div class="room-dial"><span aria-hidden="true"></span><output id="climate-output" for="climate-control"></output>
   <input id="climate-control" data-control="temp" type="range" min="16" max="28" value="${automation.temp}"></div>
   <button type="button" aria-label="${tr('Підвищити температуру','Raise temperature')}" data-step="1">+</button>
  </div>
  ${rangeRow('humidity',30,65)}${toggleRow('ventilation')}${toggleRow('floor')}
 </section>
 <section data-system-section="media">
   <div class="room-track"></div>
   <div class="music-controls">
    <button type="button" data-track="-1" aria-label="${tr('Попередня мелодія','Previous track')}">‹</button>
    <button type="button" data-play aria-pressed="false"></button>
    <button type="button" data-track="1" aria-label="${tr('Наступна мелодія','Next track')}">›</button>
   </div>
   ${rangeRow('volume',0,100)}
   <p class="demo-note">${tr('Звук відтворюється на цьому пристрої.','Audio plays on this device.')}</p>
 </section>
 <section data-system-section="security">
  <div class="sensor-status" role="status"></div>
  ${toggleRow('armed')}${toggleRow('motion')}${toggleRow('camera')}
  <div class="camera-panel" hidden>
   <div class="camera-still" role="img"></div>
   <div class="camera-tabs" role="group" aria-label="${t.film}">${tabs(['entry','house','kitchen'],[t.entry,t.house,t.kitchen],'camera')}</div>
  </div>
  ${['locked','gate','leak','smoke','gas'].map(toggleRow).join('')}
 </section>
 <section data-system-section="drives">
  <div class="system-toggle-row"><span>${ui.curtains}</span><button type="button" data-curtains aria-label="${ui.curtains}" aria-pressed="false"></button></div>
  ${toggleRow('window')}${toggleRow('gate')}${toggleRow('locked')}
 </section>
 <section data-system-section="home">
  ${['robot','washer','irrigation','tariff'].map(toggleRow).join('')}
  <button type="button" data-all-off>${t.alloff} ↗</button>
 </section>
 <section data-system-section="solar">
  <div class="solar-readout"></div>
  ${rangeRow('solar',0,100)}${toggleRow('battery')}
  <p class="demo-note">${tr('Модель станції на 5 кВт. Змінюйте сонячність і навантаження в «Побуті».','Simulated 5 kW system. Adjust sunlight here and switch appliances under Home.')}</p>
 </section>
 <section data-system-section="monitor"><h4>${t.monitor}</h4><div class="monitor-readout"></div></section>
 <section data-system-section="voice">
  <h4>${t.voice}</h4>
  <button type="button" data-listen aria-pressed="false"></button>
  <p class="demo-note">${tr('Браузер може передати голос на сервер розпізнавання. Без мікрофона натисніть команду.','Your browser may send audio to a speech service. Tap a command to try it without a microphone.')}</p>
  <div class="voice-response" role="status"></div>
  <div class="voice-examples">${commandList[locale].map((cmd,i)=>`<button type="button" data-command="${i}">${cmd}</button>`).join('')}</div>
 </section>
 <div class="system-summary" role="status"></div>
 <div class="automation-foot"><button type="button" data-reset>${ui.reset} ↺</button></div>
 </div>`;
}

// Keep the native slider for keyboard and assistive technology.
function bindRoomDial(panel){
 const dial=panel.querySelector('.room-dial'),input=dial.querySelector('input');
 function turn(event){
  const r=dial.getBoundingClientRect(),x=event.clientX-r.left-r.width/2,y=event.clientY-r.top-r.height/2;
  if(Math.hypot(x,y)<r.width*.18)return;
  const angle=Math.atan2(x,-y)*180/Math.PI;
  if(Math.abs(angle)>150)return;
  input.value=Math.round(22+angle/22.5);
  systemInput({target:input});
 }
 dial.onpointerdown=event=>{
  if(!event.isPrimary||event.button!==0)return;
  event.preventDefault();
  input.focus({preventScroll:true});
  dial.setPointerCapture(event.pointerId);
  turn(event);
 };
 dial.onpointermove=event=>{if(dial.hasPointerCapture(event.pointerId))turn(event);};
 panel.onpointermove=event=>{
  if(event.pointerType!=='mouse'||event.buttons||reduced.matches)return;
  const r=panel.getBoundingClientRect();
  panel.style.setProperty('--reflection',45*(event.clientX-r.left)/r.width+'% '+25*(event.clientY-r.top)/r.height+'%');
 };
}

// Original looping phrases synthesised only after pressing Play.
const phrases=[
 [60,64,67,71,74,71,67,64,57,60,64,67,71,67,64,60],
 [62,69,72,76,74,69,65,60,58,65,69,72,70,65,62,60],
 [52,59,62,66,67,66,62,59,48,55,59,62,64,62,59,55]
];
let player=null,recognition=null,trackPosition=0;
function silence(){
 if(player){clearInterval(player.timer);player.context.close().catch(()=>{});player=null;}
 systemState.music=false;
}
async function playMusic(){
 silence();
 systemState.audioError=false;
 let session;
 try{
  const context=new AudioContext(),bus=context.createGain();
  session=player={context,bus};
  bus.gain.value=systemState.volume/100;
  bus.connect(context.destination);
  await context.resume();
  if(player!==session)return;
  const notes=phrases[systemState.track];

  function note(){
   const time=context.currentTime,osc=context.createOscillator(),env=context.createGain();
   osc.frequency.value=440*2**((notes[trackPosition++%notes.length]-69)/12);
   env.gain.setValueAtTime(0,time);
   env.gain.linearRampToValueAtTime(.12,time+.06);
   env.gain.exponentialRampToValueAtTime(.0001,time+2);
   osc.connect(env).connect(bus);
   osc.start(time);osc.stop(time+2);
  }
  note();session.timer=setInterval(note,[475,360,620][systemState.track]);
  systemState.music=true;
 }catch{
  if(player!==session&&session)return;
  silence();systemState.audioError=true;
 }
 updateAutomation();
}
function stopListening(){
 const current=recognition;
 recognition=null;
 if(current){current.abort();systemState.voiceNote='';}
}
function stopDemoMedia(){
 trackPosition=0;silence();stopListening();
}
function pauseDemo(){
 stopDemoMedia();
 if(typeof activeChapter!=='undefined'&&activeChapter===4)updateAutomation();
}
// Scrolling past the last chapter can leave its frame selected off screen.
if('IntersectionObserver' in window){
 const story=document.querySelector('.story');
 if(story)new IntersectionObserver(entries=>{
  if(!entries[0].isIntersecting&&(player||recognition))pauseDemo();
 }).observe(story);
}
addEventListener('pagehide',pauseDemo);
document.addEventListener('visibilitychange',()=>{if(document.hidden)pauseDemo();});

function setLight(value){
 if(value>0)systemState.lastLight=value;
 automation.light=value;
}
function applyPreset(index){
 stopDemoMedia();
 Object.assign(systemState,systemDefaults,{group:systemState.group,armed:index===3,solar:[70,8,0,50][index]});
 automation={preset:index,...presets[index]};
 setLight(automation.light);
}
function executeCommand(index){
 stopListening();
 automation.preset=-1;
 switch(index){
  case 0:setLight(systemState.lastLight);break;
  case 1:setLight(0);break;
  case 2:automation.curtains=true;break;
  case 3:automation.curtains=false;break;
  case 4:applyPreset(1);break;
  case 5:systemState.armed=automation.armed=true;break;
 }
 systemState.voiceNote='✓ '+commandList[locale][index];
 updateAutomation();
}
function listen(){
 const t=systemCopy[locale];
 if(recognition){stopListening();updateSystems();return;}
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Speech){systemState.voiceNote=t.unavailable;updateSystems();return;}
 try{
  const session=recognition=new Speech();
  session.lang=locale==='uk'?'uk-UA':'en-US';
  session.maxAlternatives=3;
  session.onresult=event=>{
   if(recognition!==session)return;
   const normalize=text=>text.toLowerCase().replace(/[.,!?]/g,'').trim();
   const phrases=Array.from(event.results[0],item=>normalize(item.transcript));
   const index=commandList[locale].findIndex(text=>phrases.includes(normalize(text)));
   if(index>=0)executeCommand(index);
   else systemState.voiceNote=t.unknown;
  };
  session.onerror=()=>{if(recognition===session)systemState.voiceNote=t.unavailable;};
  session.onend=()=>{
   if(recognition!==session)return;
   recognition=null;
   if(systemState.voiceNote===t.listening)systemState.voiceNote=t.unknown;
   updateSystems();
  };
  systemState.voiceNote=t.listening;
  session.start();
 }catch{recognition=null;systemState.voiceNote=t.unavailable;}
 updateSystems();
}

function systemClick(b){
 if(!b.closest('.automation-panel'))return;
 const d=b.dataset,s=systemState;
 if(b.classList.contains('home-fold')){
  const open=b.getAttribute('aria-expanded')!=='true';
  b.setAttribute('aria-expanded',String(open));
  document.querySelector('#system-console').hidden=!open;
  if(!open)pauseDemo();
  return;
 }
 if(d.systemGroup){
  stopListening();
  s.group=d.systemGroup;s.focus='';
  s.voiceNote='';
 }else if(d.preset!==undefined)applyPreset(Number(d.preset));
 else if(d.reset!==undefined){s.group='light';applyPreset(0);}
 else if(d.allOff!==undefined)applyPreset(3);
 else if(d.listen!==undefined){listen();return;}
 else if(d.command!==undefined){executeCommand(Number(d.command));return;}
 else if(d.camera){s.view=d.camera;s.focus='camera';}
 else if(d.track){
  trackPosition=0;
  s.track=(s.track+Number(d.track)+phrases.length)%phrases.length;
  if(s.music)playMusic();
 }else if(d.play!==undefined){
  if(player)silence();else playMusic();
 }else{
  automation.preset=-1;
  if(d.system){
   const key=d.system;s.focus=key;s[key]=!s[key];
   if(key==='armed')automation.armed=s.armed;
   if(key==='motion'&&s.motion)s.view='entry';
  }else if(d.curtains!==undefined){s.focus='curtains';automation.curtains=!automation.curtains;}
  else if(d.step)automation.temp=Math.min(28,Math.max(16,automation.temp+Number(d.step)));
  else if(b.classList.contains('room-power'))setLight(automation.light?0:s.lastLight);
 }
 updateAutomation();
}
function systemInput({target}){
 const {control,systemRange}=target.dataset;
 if(control==='light')setLight(target.valueAsNumber);
 else if(control==='temp')automation.temp=target.valueAsNumber;
 else if(systemRange){
  systemState[systemRange]=target.valueAsNumber;
  if(systemRange==='volume'&&player)player.bus.gain.setTargetAtTime(systemState.volume/100,player.context.currentTime,.03);
 }else return;
 automation.preset=-1;
 updateAutomation();
}

// Illustrative instantaneous power balance, in kW. The battery is limited to 2 kW.
function energyBalance(t){
 const s=systemState;
 const generation=s.solar*.05;
 const load=.3+automation.light*.004+Number(s.washer)*1.8+Number(s.robot)*.06+
  Number(s.irrigation)*.45+Number(s.floor)*1.5+Number(s.ventilation)*.15+Number(s.music)*.04;
 const battery=s.battery?Math.max(-2,Math.min(2,generation-load)):0;
 const grid=load+battery-generation;
 const format=new Intl.NumberFormat(locale,{minimumFractionDigits:2,maximumFractionDigits:2});
 return [[t.generation,generation],[t.load,load],[battery<0?t.discharge:t.charge,battery],[grid<0?t.export:t.grid,grid]]
  .map(([key,value])=>[key,format.format(Math.abs(value))+' '+t.unit]);
}
function statusRows(node,rows){
 node.replaceChildren(...rows.map(([name,value])=>{
  const line=document.createElement('div'),out=document.createElement('span');
  line.textContent=name;out.textContent=value;line.append(out);return line;
 }));
}
function automationSceneAsset(){
 const s=systemState;
 if(s.group==='security'){
  if(['leak','gas','smoke'].includes(s.focus))return 'kitchen';
  if(s.camera&&s.focus==='camera'&&s.view!=='entry')return s.view;
  return s.gate?'entryOpen':'entry';
 }
 if(s.group==='drives'&&['gate','locked'].includes(s.focus))return s.gate?'entryOpen':'entry';
 if(s.group==='climate')return 'climate';
 if(s.group==='home')return s.focus==='robot'?'climate':s.focus==='washer'?'kitchen':'house';
 if(s.group==='solar'||s.group==='monitor')return 'house';
 if(s.group==='drives')return automation.curtains&&s.focus!=='window'?'privacy':'interior';
 return automation.curtains?'privacy':automation.asset||'interior';
}

function updateSystems(){
 if(activeChapter!==4)return;
 const p=document.querySelector('.automation-panel'),t=systemCopy[locale],s=systemState,ui=storyUI[locale];
 const find=selector=>p.querySelector(selector);
 const state=k=>s[k]?t.on:t.off;
 const access=k=>s[k]?t.open:t.closed;
 p.dataset.theme=automation.asset==='night'?'night':'day';
 p.style.setProperty('--level',automation.light+'%');
 p.style.setProperty('--arc',(automation.temp-16)*22.5+'deg');
 find('#light-control').setAttribute('aria-valuetext',automation.light+'%');
 find('#climate-control').setAttribute('aria-valuetext',automation.temp+' °C');
 find('.room-power').setAttribute('aria-checked',String(automation.light>0));
 p.querySelectorAll('[data-system-section]').forEach(el=>el.hidden=el.dataset.systemSection!==s.group);
 p.querySelectorAll('[data-system-group]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.systemGroup===s.group)));
 const selection=systemGroups.indexOf(s.group);
 find('.system-group-tabs').style.setProperty('--column',selection%3);
 find('.system-group-tabs').style.setProperty('--row',Math.floor(selection/3));
 p.querySelectorAll('[data-system]').forEach(b=>{
  const k=b.dataset.system;
  b.setAttribute('aria-pressed',String(s[k]));
  b.textContent=k==='locked'?(s.locked?t.lockedState:t.unlocked):['gate','window'].includes(k)?access(k):state(k);
 });
 p.querySelectorAll('[data-system-output]').forEach(o=>o.value=s[o.dataset.systemOutput]+'%');
 p.querySelectorAll('[data-system-range]').forEach(r=>r.value=s[r.dataset.systemRange]);
 const alerts=[s.motion?t.alert:'',s.leak?t.valve:'',s.smoke?t.alarm:'',s.gas?t.gasOff:''].filter(Boolean);
 const sensor=alerts.join(' · ')||t.normal;
 const armed=s.armed?ui.armed:ui.home;
 find('.sensor-status').textContent=sensor;
 find('.camera-panel').hidden=!s.camera;
 if(s.camera&&s.group==='security'){
  const view=s.view==='entry'&&s.gate?'entryOpen':s.view;
  const photo=find('.camera-still');
  photo.style.backgroundImage=`url("${assets[view]}")`;
  photo.setAttribute('aria-label',t.film+' · '+t[s.view]);
  photo.textContent=t.film+' · '+t[s.view];
  p.querySelectorAll('[data-camera]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.camera===s.view)));
 }
 find('.room-track').textContent=t.tracks[s.track];
 find('[data-play]').textContent=s.music?demoText('Пауза','Pause'):demoText('Слухати','Play');
 find('[data-play]').setAttribute('aria-pressed',String(s.music));
 find('[data-listen]').textContent=recognition?demoText('Зупинити','Stop'):demoText('Сказати команду','Speak a command');
 find('[data-listen]').setAttribute('aria-pressed',String(!!recognition));
 find('.voice-response').textContent=s.voiceNote;
 if(s.group==='solar')statusRows(find('.solar-readout'),energyBalance(t));
 if(s.group==='monitor')statusRows(find('.monitor-readout'),[
  [ui.light,automation.light+'%'],[ui.climate,automation.temp+' °C'],[t.humidity,s.humidity+'%'],
  [ui.security,armed],[t.camera,state('camera')],[t.gate,access('gate')],[ui.curtains,automation.curtains?ui.closed:ui.opened],
  [t.groups[2],state('music')],[t.washer,state('washer')],[t.robot,state('robot')],[t.irrigation,state('irrigation')],...energyBalance(t)
 ]);
 const summary={
  light:'',climate:'',drives:'',
  security:armed,monitor:sensor,
  home:[s.robot?t.robotRun:'',s.irrigation?t.watering:'',s.tariff?t.night:''].filter(Boolean).join(' · '),
  media:s.audioError?demoText('Звук недоступний','Audio unavailable'):'',
  voice:'',solar:''
 };
 find('.system-summary').textContent=summary[s.group];
 const root=document.querySelector('.story-sticky'),key=automationSceneAsset(),preview=find('.scene-preview');
 const photo=find('.scene-photo');
 photo.style.backgroundImage=`url("${assets[key]}")`;
 photo.setAttribute('aria-label',ui.concept+' · '+t.groups[selection]);
 const lit=['light','media','voice'].includes(s.group);
 const brightness=lit ? .45+automation.light*.0055 : s.group==='solar' ? .55+s.solar*.0045 : 1;
 preview.style.setProperty('--scene-light',brightness);
 preview.classList.toggle('scene-biodynamic',s.biodynamic&&lit);
 root.dataset.controlGroup=s.group;
 root.classList.toggle('device-biodynamic',s.biodynamic&&lit);
 root.style.setProperty('--light',brightness);
}
