# encoding: utf-8
class Game_Actor; def initialize(id,name,xp); @actor_id=id; @name=name; @level=3; @hp=50; @mp=10; @tp=0; @nickname="Hero"; @exp={1=>120}; @class_id=1; @param_plus=[0,0,1,2,0,0,3,0]; end; end
class Game_Actors; def initialize; @data=[nil, Game_Actor.new(1,"Ältere Ñame",1), Game_Actor.new(2,"Bob",2)]; end; end
class Game_Party; def initialize(a); @gold=1234; @steps=77; @items={1=>3, 5=>9}; @weapons={2=>1}; @armors={}; @actors=[1,2]; @f=1.5; @nan=Float::NAN; end; end
class Game_Switches; def initialize; @data=[nil,true,false,nil,true]; end; end
class Game_Variables; def initialize; @data=[nil,10,0,-5,2**40]; end; end
class Table; def initialize; @s="\x01\x00\x00\x00\x02\x00\x00\x00\x01\x00\x00\x00\x01\x00\x00\x00\x01\x00\x00\x00\x07\x00".b; end; def _dump(l); @s; end; def self._load(s); t=allocate; t.instance_variable_set(:@s,s); t; end; end
class Holder; def initialize(t); @t=t; @t2=t; @sym=:foo; @h={:a=>1,:b=>[1,2]}; @str="日本語"; @sj="こんにちは".encode("Windows-31J"); @bin="\xff\x01".b; @r=1..3 rescue nil; end; end
acts=Game_Actors.new
shared=Table.new
File.open("vxa.rvdata2","wb") do |f|
  Marshal.dump({:characters=>[["a",0]], :playtime_s=>"00:01:02"}, f)
  Marshal.dump({:system=>Holder.new(shared), :switches=>Game_Switches.new, :variables=>Game_Variables.new, :actors=>acts, :party=>Game_Party.new(acts), :self=>{[1,2,3]=>true, "k"=>1}}, f)
end
File.open("xp.rxdata","wb") do |f|
  Marshal.dump([["a",0]], f); Marshal.dump(77, f)
  Marshal.dump(Game_Switches.new, f); Marshal.dump(Game_Variables.new, f)
  Marshal.dump(acts, f)
  p=Game_Party.new(acts); p.instance_variable_set(:@actors,[acts.instance_variable_get(:@data)[1]])
  Marshal.dump(p, f)
end
