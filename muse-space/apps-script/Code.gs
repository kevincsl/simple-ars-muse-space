// ARS 即時投票後端（Google Apps Script + 試算表）
var SHEET_ID = 'YOUR_SPREADSHEET_ID';
var ADMIN_KEY = 'CHANGE-ME'; // 講者控制金鑰，請改成自己的

function ss_(){ return SpreadsheetApp.openById(SHEET_ID); }
function sheet_(name){
  var s = ss_().getSheetByName(name);
  if(!s){ s = ss_().insertSheet(name); }
  return s;
}
function getState_(){
  var v = sheet_('state').getRange('A1').getValue();
  if(!v) return {status:'idle', title:'ARS 即時投票', code:'', question:null, qIndex:0, total:0};
  return JSON.parse(v);
}
function setState_(st){ sheet_('state').getRange('A1').setValue(JSON.stringify(st)); }

function doGet(e){
  var action = (e.parameter.action||'');
  if(action==='state'){
    return ContentService.createTextOutput(JSON.stringify(getState_()))
      .setMimeType(ContentService.MimeType.JSON);
  }
  if(action==='results'){
    var st = getState_();
    var rows = sheet_('votes').getDataRange().getValues();
    var votes = [];
    for(var i=1;i<rows.length;i++){
      if(String(rows[i][1])===String(st.sessionId) && Number(rows[i][2])===Number(st.qIndex)){
        votes.push({choice:rows[i][3], text:rows[i][4], name:rows[i][5], ts:rows[i][6]});
      }
    }
    return ContentService.createTextOutput(JSON.stringify({state:st, votes:votes}))
      .setMimeType(ContentService.MimeType.JSON);
  }
  return HtmlService.createHtmlOutputFromFile('Audience')
    .setTitle('ARS 即時投票')
    .addMetaTag('viewport','width=device-width, initial-scale=1');
}

function doPost(e){
  var body = {};
  try{ body = JSON.parse(e.postData.contents); }catch(err){}
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try{
    if(body.action==='vote'){
      var st = getState_();
      if(st.status!=='voting') return json_({ok:false,error:'not voting'});
      sheet_('votes').appendRow([new Date(), st.sessionId||'', st.qIndex||0,
        body.choice==null?'':body.choice, body.text||'', body.name||'', Date.now()]);
      return json_({ok:true});
    }
    if(body.action==='admin'){
      if(body.key!==ADMIN_KEY) return json_({ok:false,error:'bad key'});
      setState_(body.state);
      return json_({ok:true});
    }
    return json_({ok:false,error:'unknown'});
  } finally { lock.releaseLock(); }
}
function json_(o){
  return ContentService.createTextOutput(JSON.stringify(o))
    .setMimeType(ContentService.MimeType.JSON);
}

// 學生頁（google.script.run）用
function getStateJson(){ return JSON.stringify(getState_()); }
function voteJson(payload){
  var body = JSON.parse(payload);
  var lock = LockService.getScriptLock(); lock.waitLock(10000);
  try{
    var st = getState_(); if(st.status!=='voting') return JSON.stringify({ok:false});
    sheet_('votes').appendRow([new Date(), st.sessionId||'', st.qIndex||0,
      body.choice==null?'':body.choice, body.text||'', body.name||'', Date.now()]);
    return JSON.stringify({ok:true});
  } finally { lock.releaseLock(); }
}
