// Echo / Arduino UNO R3 (5 V ATmega328P), monophonic, NO serial key IDs.
// D2..D9 each to NO and via its own 3.3k to 5V. COM to GND. D10 -> 1k -> passive piezo -> GND.
// Never drive a low impedance speaker directly. Set SELF_TEST true only for setup.
#include <Arduino.h>
const byte AUDIO = 10;
const byte INPUTS[8] = {2,3,4,5,6,7,8,9};
const unsigned int HZ[8] = {523,587,659,698,784,880,988,1047};
const bool SELF_TEST = false;
const unsigned long DEBOUNCE_MS=12, TONE_MS=200, GAP_MS=65;
bool raw[8], down[8];
unsigned long changed[8], lastPlayed;
bool armed=true;
void setup() {
  pinMode(AUDIO,OUTPUT);
  pinMode(LED_BUILTIN,OUTPUT);
  for (byte i=0;i<8;++i){
    pinMode(INPUTS[i],INPUT_PULLUP);
    down[i]=raw[i]=(digitalRead(INPUTS[i])==LOW);
  }
  if(SELF_TEST){
    delay(2000);
    for (byte i=0;i<8;++i){tone(AUDIO,HZ[i],TONE_MS);delay(500);}
  }
  lastPlayed=millis()-TONE_MS-GAP_MS;
}
void loop(){
  unsigned long t=millis();
  byte fresh=0,held=0,idx=0;
  for(byte i=0;i<8;++i){
    bool v=(digitalRead(INPUTS[i])==LOW);
    if(v!=raw[i]){raw[i]=v;changed[i]=t;}
    if(v!=down[i] && t-changed[i]>=DEBOUNCE_MS){
      down[i]=v;
      if(v){++fresh;idx=i;}
    }
    if(down[i])++held;
  }
  if(held==0)armed=true;
  if(fresh){
    if(armed && held==1 && fresh==1 && t-lastPlayed>=TONE_MS+GAP_MS){
      tone(AUDIO,HZ[idx],TONE_MS);
      lastPlayed=t;
    }
    armed=false; // release all keys before another onset
  }
  digitalWrite(LED_BUILTIN,(held>1 || t-lastPlayed<TONE_MS)?HIGH:LOW);
}
