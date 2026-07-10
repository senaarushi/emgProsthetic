#include <Servo.h>
#include <math.h>

Servo esc;

// ----------------------------
// ESC Settings
// ----------------------------

const int ESC_PIN = 9;

const int NEUTRAL = 1500;
const int MIN_PWM = 1000;
const int MAX_PWM = 2000;

// Current output
int currentPWM = NEUTRAL;

// Emergency stop flag
bool stopRequested = false;

// --------------------------------------------------
// Write PWM
// --------------------------------------------------

void writePWM(int pwm)
{
    pwm = constrain(pwm, MIN_PWM, MAX_PWM);

    currentPWM = pwm;

    esc.writeMicroseconds(pwm);
}

// --------------------------------------------------
// Cosine Ramp
// --------------------------------------------------

bool cosineRamp(int startPWM, int endPWM, int rampTime)
{
    if (rampTime <= 0)
    {
        writePWM(endPWM);
        return true;
    }

    const int interval = 10;

    int steps = rampTime / interval;

    if (steps < 2)
        steps = 2;

    for (int i = 0; i <= steps; i++)
    {
        if (stopRequested)
            return false;

        float t = (float)i / steps;

        // Smooth S curve
        float ease = 0.5 - 0.5 * cos(PI * t);

        int pwm = startPWM + (endPWM - startPWM) * ease;

        writePWM(pwm);

        delay(interval);
    }

    return true;
}

// --------------------------------------------------
// Emergency Stop
// --------------------------------------------------

void emergencyStop()
{
    stopRequested = true;
}

// --------------------------------------------------
// Execute Motion
// --------------------------------------------------

void executeMove(
    int targetPWM,
    int holdTime,
    int accelTime,
    int decelTime,
    int neutralPause)
{
    stopRequested = false;

    bool changingDirection = false;

    if ((currentPWM > NEUTRAL && targetPWM < NEUTRAL) ||
        (currentPWM < NEUTRAL && targetPWM > NEUTRAL))
    {
        changingDirection = true;
    }

    // -----------------------------
    // Change direction safely
    // -----------------------------

    if (changingDirection)
    {
        if (!cosineRamp(currentPWM, NEUTRAL, decelTime))
            return;

        delay(neutralPause);
    }

    // -----------------------------
    // Accelerate
    // -----------------------------

    if (!cosineRamp(currentPWM, targetPWM, accelTime))
        return;

    // -----------------------------
    // Hold
    // -----------------------------

    unsigned long start = millis();

    while (millis() - start < holdTime)
    {
        if (stopRequested)
            break;

        delay(5);
    }

    // -----------------------------
    // Decelerate
    // -----------------------------

    cosineRamp(currentPWM, NEUTRAL, decelTime);

    delay(neutralPause);

    Serial.println("DONE");
}

// --------------------------------------------------
// Parse Serial
// --------------------------------------------------

void parseCommand(String line)
{
    line.trim();

    if (line == "STOP")
    {
        emergencyStop();

        cosineRamp(currentPWM, NEUTRAL, 800);

        Serial.println("DONE");

        return;
    }

    int comma1 = line.indexOf(',');
    int comma2 = line.indexOf(',', comma1 + 1);
    int comma3 = line.indexOf(',', comma2 + 1);
    int comma4 = line.indexOf(',', comma3 + 1);

    if (comma4 == -1)
        return;

    int pwm =
        line.substring(0, comma1).toInt();

    int duration =
        line.substring(comma1 + 1, comma2).toInt();

    int accel =
        line.substring(comma2 + 1, comma3).toInt();

    int decel =
        line.substring(comma3 + 1, comma4).toInt();

    int pause =
        line.substring(comma4 + 1).toInt();

    pwm = constrain(pwm, MIN_PWM, MAX_PWM);

    executeMove(
        pwm,
        duration,
        accel,
        decel,
        pause
    );
}

// --------------------------------------------------
// Setup
// --------------------------------------------------

void setup()
{
    Serial.begin(115200);

    esc.attach(ESC_PIN);

    writePWM(NEUTRAL);

    delay(3000);

    Serial.println("READY");
}

// --------------------------------------------------
// Loop
// --------------------------------------------------

void loop()
{
    if (Serial.available())
    {
        String line = Serial.readStringUntil('\n');

        parseCommand(line);
    }
}