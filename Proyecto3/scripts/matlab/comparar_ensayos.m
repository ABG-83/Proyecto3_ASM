function R = comparar_ensayos(carpeta)
% Ejemplo: comparar_ensayos('datos/historicos') desde la raiz del paquete.
f=dir(fullfile(carpeta,'*.csv')); M=struct([]);
for k=1:numel(f)
 a=fullfile(f(k).folder,f(k).name);[p,n]=fileparts(a);
 if ~isfile(fullfile(p,[n '.txt'])),continue;end
 m=metricas(a);M=[M;m]; %#ok<AGROW>
end
if isempty(M),R=table();return;end
R=struct2table(M);disp(R);writetable(R,fullfile(carpeta,'metricas_resultados.csv'));
end
