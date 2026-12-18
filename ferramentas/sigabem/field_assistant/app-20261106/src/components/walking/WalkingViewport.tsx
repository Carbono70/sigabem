import { useEffect, useRef } from "react";
import Map from "ol/Map";
import View from "ol/View";
import Feature from "ol/Feature";
import Point from "ol/geom/Point";
import LineString from "ol/geom/LineString";
import { circular } from "ol/geom/Polygon";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import { fromLonLat } from "ol/proj";
import { Style, Stroke, Fill, Text, Circle } from "ol/style";
import { createEmpty, extend, isEmpty } from "ol/extent";
import "ol/ol.css";
import { canvasToken } from "@/lib/tactile/map-presentation";
import { createContextLayer } from "@/lib/tactile/context-layer";
import { observedTrace } from "@/lib/walking/trace";
import type { WalkingPlan } from "@/lib/walking/model";
import type { Sensors } from "@/lib/tactile/sensors";
import { missionCoordinates,type LivePosition } from "@/lib/walking/live-position";
export default function WalkingViewport({plan,sensors,current,labels,reframe}:{plan:WalkingPlan;sensors?:Sensors | undefined;current:LivePosition | null;labels:boolean;reframe:number}){
  const root=useRef<HTMLDivElement>(null),map=useRef<Map | null>(null),observed=useRef(new VectorSource()),live=useRef(new VectorSource()),labelRef=useRef(labels);
  labelRef.current=labels;
  useEffect(()=>{
    if(!root.current)return;
    const color=(key:string)=>canvasToken(root.current ?? document.documentElement,key),planned=new VectorSource();
    if(plan.suggestedLine)planned.addFeature(new Feature({geometry:new LineString(plan.suggestedLine.map(p=>fromLonLat(p)))}));
    for(const p of [{...plan.start,label:`Início: ${plan.start.label}`},...plan.points.map((p,i)=>({...p,label:`${i+1}. ${p.label}`})),{...plan.end,label:`${plan.circuit ? "Retorno":"Fim"}: ${plan.end.label}`}])if(p.coordinate)planned.addFeature(new Feature({geometry:new Point(fromLonLat(p.coordinate)),label:p.label}));
    const context=createContextLayer(plan.context ?? {type:"FeatureCollection",features:[]},()=>labelRef.current,color);
    const instance=new Map({target:root.current,controls:[],view:new View({maxZoom:23}),layers:[context,new VectorLayer({source:planned,style:f=>new Style({stroke:new Stroke({color:color("primary"),width:5,lineDash:[10,8]}),image:new Circle({radius:7,fill:new Fill({color:color("primary")})}),text:new Text({text:labelRef.current ? f.get("label"):"",font:"bold 15px sans-serif",offsetY:-18,fill:new Fill({color:color("foreground")}),stroke:new Stroke({color:color("background"),width:4})})})}),new VectorLayer({source:observed.current,style:f=>new Style({stroke:new Stroke({color:color("destructive"),width:f.get("accuracy") ? 1:3}),image:new Circle({radius:4,fill:new Fill({color:color("destructive")})})})})]});
    instance.addLayer(new VectorLayer({source:live.current,style:f=>new Style({stroke:new Stroke({color:color("primary"),width:2}),image:new Circle({radius:9,fill:new Fill({color:color("primary")}),stroke:new Stroke({color:color("background"),width:3})}),...(f.get("accuracy") ? {fill:new Fill({color:color("secondary")})}:{})})}));
    map.current=instance;
    const extent=createEmpty();const bounds=planned.getExtent();if(bounds && !isEmpty(bounds))extend(extent,bounds);else {const fallback=context.getSource()?.getExtent();if(fallback && !isEmpty(fallback))extend(extent,fallback);}
    if(!isEmpty(extent))instance.getView().fit(extent,{padding:[45,35,45,35],maxZoom:19});
    const observer=new ResizeObserver(()=>instance.updateSize());observer.observe(root.current);
    return()=>{observer.disconnect();instance.setTarget(undefined);map.current=null;};
  },[plan]);
  useEffect(()=>{map.current?.getLayers().forEach(layer=>layer.changed());},[labels]);
  useEffect(()=>{
    observed.current.clear();const trace=observedTrace(sensors);
    for(const line of trace.lines)observed.current.addFeature(new Feature(new LineString(line.map(p=>fromLonLat(p)))));
    for(const fix of trace.fixes)observed.current.addFeature(new Feature(new Point(fromLonLat(fix.coordinate))));
  },[sensors]);
  useEffect(()=>{live.current.clear();if(!current)return;live.current.addFeature(new Feature(new Point(fromLonLat(current.coordinate))));if(current.accuracy>0)live.current.addFeature(new Feature({geometry:circular(current.coordinate,current.accuracy,48).transform("EPSG:4326","EPSG:3857"),accuracy:true}));},[current?.timestamp,current?.accuracy,current?.coordinate[0],current?.coordinate[1]]);
  useEffect(()=>{const extent=createEmpty(),coordinates=missionCoordinates(plan);for(const coordinate of coordinates){const [x,y]=fromLonLat(coordinate);if(x!==undefined && y!==undefined)extend(extent,[x,y,x,y]);}if(isEmpty(extent))map.current?.getLayers().forEach(layer=>{if(layer instanceof VectorLayer){const source=layer.getSource();if(source && !isEmpty(source.getExtent()))extend(extent,source.getExtent());}});if(!isEmpty(extent))map.current?.getView().fit(extent,{padding:[45,35,45,35],maxZoom:19});},[reframe,plan]);
  return <div ref={root} className="h-full w-full bg-background" role="region" aria-label="Mapa offline da Caminhada" data-current-position={current ? "available":"absent"} data-current-accuracy={current?.accuracy} data-accuracy-circles={current && current.accuracy>0 ? 1:0}/>;
}
