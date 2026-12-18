import {test} from 'node:test';
import assert from 'node:assert/strict';
import {hull,rectangle,corridor,placeLabel,overlaps,obstacleIndex} from '../dist/annotations.js';

test('rótulo procura espaço ao lado da curva e evita edifícios e caminhos',()=>{
 const building=rectangle(100,80,60,20,0),path=corridor({x:0,y:132},{x:200,y:132},3),obstacles=[building,path];
 const p=placeLabel({x:100,y:100},obstacleIndex(obstacles),[],300,200);
 assert.ok(p);assert.ok(Math.hypot(p.x-100,p.y-100)<=30);
 for(const obstacle of obstacles){assert.equal(overlaps(p.box,obstacle),false);assert.equal(overlaps(corridor({x:100,y:100},p,.6),obstacle),false);}
});
test('esconde rótulo sem espaço, inclusive quando a curva está sobre uma edificação',()=>{
 assert.equal(placeLabel({x:100,y:100},[rectangle(100,100,120,100,0)],[],300,200),null);
 const first=placeLabel({x:100,y:100},[],[],300,200);assert.ok(first);
 const second=placeLabel({x:100,y:100},[],[first.box],300,200);assert.ok(second);assert.equal(overlaps(first.box,second.box),false);
});
test('silhueta projetada cobre o volume e índice limita polígonos fora da tela',()=>{
 const poly=hull([{x:0,y:0},{x:10,y:0},{x:10,y:10},{x:0,y:10},{x:5,y:5}]);assert.equal(poly.length,4);
 assert.equal(overlaps(poly,rectangle(5,5,2,2,0)),true);
 const huge=rectangle(0,0,1e8,1e8,0),query=obstacleIndex([huge],64,{width:300,height:200});assert.deepEqual(query(rectangle(50,50)),[huge]);
});
