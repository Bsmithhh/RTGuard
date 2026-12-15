// CPP-5: output to std::cout and the other standard streams.
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

struct Point { int x, y; };

// Writes to whatever stream it is given: RTGuard can't tell which, so it
// notes the output instead of deciding.
std::ostream &operator<<(std::ostream &os, const Point &p) {
    return os << p.x << ',' << p.y;  // note
}

// A stream class of its own: not standard output.
class Log {
public:
    Log &operator<<(int) { return *this; }
    Log &operator<<(const char *) { return *this; }
};

static void report(int value) {
    std::cout << "value=" << value << '\n';  // expect: CPP-5
}

// Not a critical thread.
void *background(void *) {
    std::cout << "hello\n";
    return nullptr;
}

// rtguard: critical
void *control(void *) {
    std::cout << "tick\n";  // expect: CPP-5
    std::cout << 1 << ' ' << 2.5 << std::endl;  // expect: CPP-5
    std::cerr << "error";  // expect: CPP-5
    std::clog << 3;  // expect: CPP-5
    std::wcout << L"wide";  // expect: CPP-5
    std::cout.flush();  // expect: CPP-5
    std::cout.put('x');  // expect: CPP-5
    std::cout.write("ab", 2);  // expect: CPP-5
    std::string name = "motor";
    std::cout << name;  // expect: CPP-5
    Point p{1, 2};
    std::cout << p;  // expect: CPP-5

    // Memory and streams of your own: not reported.
    std::ostringstream text;
    text << "in memory " << 42;
    std::stringstream both;
    both << 1;
    Log log;
    log << "mine" << 7;

    std::ofstream file;
    file << 1;  // note
    report(1);
    return nullptr;
}
