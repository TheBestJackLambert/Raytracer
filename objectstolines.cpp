#include <fstream>
#include <string>
#include <map>
#include <vector>

class object{
    public:
    std::string type;
    float x;
    float y;
    float size;
    float angle;
    int color;
};

class coordinate{
    public:
    float x;
    float y;
};

class line{
    public:
    coordinate one;
    coordinate two;
    int color;
};

double pi = 3.14159265358979323846;
object nobject;
std::map <std::string, object> shapes;
std::vector <std::vector<line>> lines;

std::istream& operator>>(std::istream& is, object& obj){
    return is >> obj.type >> obj.x >> obj.y >> obj.size >> obj.angle >> obj.color;
};

void importobjects(std::string file){
    std::ifstream read(file);
    std::string sep, name;
    object current;
    while (read >> sep >> name >> current){
        shapes[name] = current;
    };
};

int main() {

}