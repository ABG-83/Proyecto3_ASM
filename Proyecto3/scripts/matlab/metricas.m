function M = metricas(archivo)
% CSV 23 columnas + TXT homonimo, un ensayo por archivo. No rellena huecos.
% Referencia comparativa: rampa de 0.25 s desde RPM inicial (decisión de diseño).
% IAE y RMSE parciales: integración sobre intervalos observados, no curva total.
T=readtable(archivo,'TextType','string');
[p,n]=fileparts(archivo); log=fileread(fullfile(p,[n '.txt']));
M=struct('archivo',string(archivo),'rpmInicial',NaN,'pulsosPostCorte',0,...
 'intervalosValidos',0,'cobertura_s',0,'IAE_parcial',NaN,'RMSE_parcial',NaN,...
 'IAE_total',NaN,'RMSE_total',NaN,'tiempoFrenado_s',NaN,'saturacion_pct',NaN,...
 'oscilacionesObservadas',NaN,'ultimoPulso_s',NaN,'actualizacionesPID',NaN);
a=regexp(log,'RPM_INICIAL=([\d.]+)','tokens','once');
c=regexp(log,'CORTE_MOTOR t_us=(\d+)','tokens','once');
if isempty(c),c=regexp(log,'t_us=(\d+) estado=FREE','tokens','once');end
b=regexp(log,'t_us=(\d+) estado=ACTIVE','tokens','once');
r=regexp(log,'t_us=(\d+) estado=RELEASE','tokens','once');
if isempty(a)||isempty(c),return;end
M.rpmInicial=str2double(a{1});cut=str2double(c{1});
if isempty(b),active=cut;else,active=str2double(b{1});end
if isempty(r),finish=Inf;else,finish=str2double(r{1});end
pulse=T.t_us-T.edad_us;
q=T.nuevo==1 & T.valido==1 & T.cota==0 & T.periodo_us>0 & isfinite(T.w) & T.huecos==0 & T.descartes==0 & T.log_perdido==0;
post=q & pulse>cut;
M.pulsosPostCorte=sum(post);
if any(post),M.ultimoPulso_s=(max(pulse(post))-cut)/1e6;end
ok=post & pulse-T.periodo_us>=active & pulse<=finish;
if any(ok)
 d=T.periodo_us(ok)/1e6; tm=(pulse(ok)-cut-T.periodo_us(ok)/2)/1e6;
 ref=M.rpmInicial*2*pi/60.*max(0,1-tm/.25);
 e=T.w(ok)-ref; M.intervalosValidos=numel(e); M.cobertura_s=sum(d);
 M.IAE_parcial=sum(abs(e).*d);M.RMSE_parcial=sqrt(sum(e.^2.*d)/sum(d));
 % Oscillations only count sign reversals outside deadband across consecutive intervals.
 sg=sign(e);sg(abs(e)<.1)=0;sg=sg(sg~=0);
 if numel(sg)>=3 && all(diff(T.pulsos(ok))==1),M.oscilacionesObservadas=sum(sg(2:end).*sg(1:end-1)<0);end
end
% Exact duration of command saturation on PID command timeline, not physical force.
cmd=regexp(log,'PID_ORDEN t_us=(\d+) u=([\d.]+) actualizaciones=(\d+)','tokens');
if ~isempty(cmd)
 t=cellfun(@(x)str2double(x{1}),cmd);u=cellfun(@(x)str2double(x{2}),cmd);
 M.actualizacionesPID=str2double(cmd{end}{3});
 if isfinite(finish)&&finish>t(1)&&all(diff(t)>=0)&&finish>=t(end)&&~any(T.log_perdido>0)
  dur=diff([t finish]);M.saturacion_pct=100*sum(dur(u<=1e-5|u>=.5-1e-5))/sum(dur);
 end
elseif ~isempty(b)&&isfinite(finish)
 % OA: no PID saturation; fraction of command at full physical range, if constant.
 ua=T.u(T.estado=="ACTIVE");
 if ~isempty(ua)&&max(ua)==min(ua),M.saturacion_pct=100*(ua(1)>=1||ua(1)<=0);end
end
% No encoder-derived proof of exact stopping time or full trajectory in these logs.
end
