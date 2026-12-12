// IRremote doit utiliser le Timer1, sinon il brise la vitesse des moteurs (pins 3 et 11)
#define IR_USE_AVR_TIMER1
#include <IRremote.hpp>
#include <LiquidCrystal.h>

// --- 1. CONFIGURATION LCD ---
// Pins: RS=6, E=10, D4=A2, D5=A3, D6=A4, D7=A5
LiquidCrystal lcd(6, 10, A2, A3, A4, A5);

// --- 2. CONFIGURATION MOTOR SHIELD REV3 ---
// Canal A (Moteur Gauche)
const int DIR_GAUCHE_PIN = 12;
const int PWM_GAUCHE_PIN = 3;
const int FREIN_GAUCHE_PIN = 9;

// Canal B (Moteur Droit - Inversé physiquement)
const int DIR_DROIT_PIN = 13;
const int PWM_DROIT_PIN = 11;
const int FREIN_DROIT_PIN = 8;

const int VITESSE = 255;

// --- 3. CAPTEUR ULTRASON AVANT (Mode 1 broche Trig/Echo) ---
const int capteurAvant = 7;   // Pin 7
const int DISTANCE_ARRET = 20; // s'arrête si obstacle à moins de 20 cm
long derniereDistance = 0;     // dernière mesure du capteur avant (0 = rien de détecté)
// Le capteur arrière (pin 4) est enlevé : la pin 4 sert maintenant à l'IR

// --- 4. RÉCEPTEUR IR ---
const int IR_PIN = 4;         // Signal (Y) -> D4

// Touches de la télécommande Elegoo
const uint8_t TOUCHE_AVANCER = 0x18; // 2
const uint8_t TOUCHE_RECULER = 0x52; // 8
const uint8_t TOUCHE_GAUCHE  = 0x08; // 4
const uint8_t TOUCHE_DROITE  = 0x5A; // 6
const uint8_t TOUCHE_STOP    = 0x1C; // 5
const uint8_t TOUCHE_POWER   = 0x45; // POWER = stop aussi

// Mets true pour voir le code des touches dans le moniteur série
// (laisse false quand Python est branché, sinon ça mélange les messages)
const bool DEBUG_IR = false;

// --- 5. BROCHES DES LED ---
const int LED_GAUCHE_PIN = 2;
const int LED_DROITE_PIN = 5;

// --- VARIABLES GLOBALES ---
String commande = "";
unsigned long tempsPrecedent = 0;
const long intervalleClignotement = 500; // 500 ms (0.5s)
bool etatLedBlink = LOW;
// Sens de chaque moteur : 1 = avance, -1 = recule, 0 = arrêt
int sensGauche = 0;
int sensDroit = 0;

// Fonction de contrôle des moteurs (avec inversion de la roue droite)
void commanderMoteur(bool gauche, int sens) {
  int dirPin = gauche ? DIR_GAUCHE_PIN : DIR_DROIT_PIN;
  int pwmPin = gauche ? PWM_GAUCHE_PIN : PWM_DROIT_PIN;
  int freinPin = gauche ? FREIN_GAUCHE_PIN : FREIN_DROIT_PIN;

  if (sens == 0) {
    analogWrite(pwmPin, 0);
    digitalWrite(freinPin, HIGH);
  } else {
    digitalWrite(freinPin, LOW);

    if (gauche) {
      // Moteur gauche normal
      digitalWrite(dirPin, sens > 0 ? HIGH : LOW);
    } else {
      // Moteur droit INVERSÉ (on inverse HIGH et LOW)
      digitalWrite(dirPin, sens > 0 ? LOW : HIGH);
    }

    analogWrite(pwmPin, VITESSE);
  }

  if (gauche) {
    sensGauche = sens;
  } else {
    sensDroit = sens;
  }
}

// Fonction de mesure pour les ultrasons (1 broche)
long mesurerDistance(int pinCapteur) {
  pinMode(pinCapteur, OUTPUT);
  digitalWrite(pinCapteur, LOW);
  delayMicroseconds(2);
  digitalWrite(pinCapteur, HIGH);
  delayMicroseconds(10);
  digitalWrite(pinCapteur, LOW);

  pinMode(pinCapteur, INPUT);
  long duration = pulseIn(pinCapteur, HIGH, 30000); // Timeout de 30ms
  if (duration == 0) return 0;
  return duration * 0.034 / 2;
}

// Vrai si un obstacle est trop proche devant (0 = le capteur ne voit rien)
bool obstacleDevant() {
  return derniereDistance > 0 && derniereDistance < DISTANCE_ARRET;
}

// Lecture de la télécommande IR
void lireIR() {
  if (!IrReceiver.decode()) return;

  // On ignore le bruit (UNKNOWN) et les répétitions quand on garde le doigt sur la touche
  bool valide = IrReceiver.decodedIRData.protocol != UNKNOWN &&
                !(IrReceiver.decodedIRData.flags & IRDATA_FLAGS_IS_REPEAT);

  if (valide) {
    uint8_t touche = IrReceiver.decodedIRData.command;

    if (DEBUG_IR) {
      Serial.print("IR: 0x");
      Serial.println(touche, HEX);
    }

    switch (touche) {
      case TOUCHE_AVANCER:
        if (obstacleDevant()) break; // refuse d'avancer s'il y a un obstacle
        commanderMoteur(true, 1);
        commanderMoteur(false, 1);
        break;
      case TOUCHE_RECULER:
        commanderMoteur(true, -1);
        commanderMoteur(false, -1);
        break;
      case TOUCHE_GAUCHE:
        // Tourne sur place : roue gauche recule, roue droite avance
        commanderMoteur(true, -1);
        commanderMoteur(false, 1);
        break;
      case TOUCHE_DROITE:
        // Tourne sur place : roue gauche avance, roue droite recule
        commanderMoteur(true, 1);
        commanderMoteur(false, -1);
        break;
      case TOUCHE_STOP:
      case TOUCHE_POWER:
        commanderMoteur(true, 0);
        commanderMoteur(false, 0);
        break;
    }
  }

  IrReceiver.resume(); // prêt pour la prochaine touche
}

void setup() {
  Serial.begin(9600);

  // Initialisation des broches moteurs
  pinMode(DIR_GAUCHE_PIN, OUTPUT);
  pinMode(PWM_GAUCHE_PIN, OUTPUT);
  pinMode(FREIN_GAUCHE_PIN, OUTPUT);
  pinMode(DIR_DROIT_PIN, OUTPUT);
  pinMode(PWM_DROIT_PIN, OUTPUT);
  pinMode(FREIN_DROIT_PIN, OUTPUT);

  // Initialisation des broches LED
  pinMode(LED_GAUCHE_PIN, OUTPUT);
  pinMode(LED_DROITE_PIN, OUTPUT);

  // Initialisation du récepteur IR
  IrReceiver.begin(IR_PIN, DISABLE_LED_FEEDBACK);

  // Initialisation de l'écran LCD : 16 colonnes et 2 lignes
  lcd.begin(16, 2);

  // Sécurité au démarrage : tout couper
  commanderMoteur(true, 0);
  commanderMoteur(false, 0);
  digitalWrite(LED_GAUCHE_PIN, LOW);
  digitalWrite(LED_DROITE_PIN, LOW);
}

void loop() {
  // --- 1. LECTURE DES COMMANDES SÉRIE (VENANT DE PYTHON) ---
  while (Serial.available() > 0) {
    char caractere = Serial.read();

    if (caractere == '\n') {
      commande.trim(); // Nettoie les espaces ou retours chariot

      if (commande == "G_ON") {
        commanderMoteur(true, 1);
      }
      else if (commande == "G_OFF") {
        commanderMoteur(true, 0);
      }
      else if (commande == "G_REV") {
        commanderMoteur(true, -1);
      }
      else if (commande == "D_ON") {
        commanderMoteur(false, 1);
      }
      else if (commande == "D_OFF") {
        commanderMoteur(false, 0);
      }
      else if (commande == "D_REV") {
        commanderMoteur(false, -1);
      }

      commande = "";
    } else {
      commande += caractere;
    }
  }

  // --- 2. LECTURE DE LA TÉLÉCOMMANDE IR ---
  lireIR();

  // --- 3. MESURE DU CAPTEUR ULTRASON ---
  long distanceAv = mesurerDistance(capteurAvant);
  long distanceAr = 0; // plus de capteur arrière, on envoie 0 pour garder le format
  derniereDistance = distanceAv;

  // --- ARRÊT D'URGENCE : obstacle devant pendant que la voiture avance ---
  // (marche aussi pour les commandes de Python ; tourner sur place et reculer restent permis)
  bool arretObstacle = false;
  if (obstacleDevant() && sensGauche > 0 && sensDroit > 0) {
    commanderMoteur(true, 0);
    commanderMoteur(false, 0);
    arretObstacle = true;
  }

  // --- 4. AFFICHAGE SUR L'ÉCRAN LCD (16x2) ---
  lcd.setCursor(0, 0);
  lcd.print("Av:");
  lcd.print(distanceAv);
  lcd.print("cm    "); // Efface les résidus

  lcd.setCursor(0, 1);
  if (arretObstacle || (obstacleDevant() && sensGauche == 0 && sensDroit == 0)) {
    lcd.print("STOP obstacle   ");
  } else if (sensGauche == 0 && sensDroit == 0) {
    lcd.print("Arret           ");
  } else if (sensDroit > sensGauche) {
    lcd.print("Virage gauche   ");
  } else if (sensGauche > sensDroit) {
    lcd.print("Virage droite   ");
  } else if (sensGauche > 0) {
    lcd.print("Avance          ");
  } else {
    lcd.print("Recule          ");
  }

  // --- 5. ENVOI DES DISTANCES VERS PYTHON ---
  // Format : "distanceAv,distanceAr" (ex: "25,0")
  if (!DEBUG_IR) {
    Serial.print(distanceAv);
    Serial.print(",");
    Serial.println(distanceAr);
  }

  // --- 6. GESTION DU CLIGNOTEMENT DES LED (SANS BLOQUER) ---
  unsigned long tempsActuel = millis();
  if (tempsActuel - tempsPrecedent >= intervalleClignotement) {
    tempsPrecedent = tempsActuel;
    etatLedBlink = !etatLedBlink;
  }

  // --- 7. APPLICATION DE LA LOGIQUE DES LED ---
  // Clignotant gauche quand la roue droite va plus vers l'avant que la gauche
  if (sensDroit > sensGauche) {
    digitalWrite(LED_GAUCHE_PIN, etatLedBlink);
  } else {
    digitalWrite(LED_GAUCHE_PIN, LOW);
  }

  // Clignotant droit quand la roue gauche va plus vers l'avant que la droite
  if (sensGauche > sensDroit) {
    digitalWrite(LED_DROITE_PIN, etatLedBlink);
  } else {
    digitalWrite(LED_DROITE_PIN, LOW);
  }

  delay(50); // Petite pause pour stabiliser le tout
}