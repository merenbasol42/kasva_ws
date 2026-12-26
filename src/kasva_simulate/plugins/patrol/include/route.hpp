// Patrol eklentisinin Gazebo'dan bağımsız kısmı: parametreler ve devriye hareketi.
#pragma once

#include <algorithm>
#include <cmath>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace kasva
{

struct Point
{
  double x{0.0};
  double y{0.0};
};

struct Pose
{
  double x{0.0};
  double y{0.0};
  double yaw{0.0};
};

struct Velocity
{
  double forward{0.0};  // m/s
  double turn{0.0};     // rad/s, sola artı
};

struct Settings
{
  std::vector<Point> waypoints;  // başlangıca göre; +x aracın başlangıçta baktığı yön
  double speed{0.5};             // m/s
  double turn_speed{0.8};        // rad/s
  double wait{1.0};              // s, her durakta
  double stop_distance{1.7};     // m, aracın merkezinden öndeki modelin merkezine; 0: durmaz
  double stop_width{1.6};        // m, önde bakılan şeridin genişliği
};

// "5 -1.2" gibi bir metinden tam count sayı okur, olmazsa std::invalid_argument atar
inline std::vector<double> parse_numbers(
  const std::string & name, const std::string & text, std::size_t count)
{
  std::istringstream stream(text);
  std::vector<double> numbers;
  double number;
  while (stream >> number) {
    numbers.push_back(number);
  }
  if (!stream.eof() || numbers.size() != count) {
    throw std::invalid_argument(
            "<" + name + "> " + std::to_string(count) + " sayı olmalı, verilen: \"" + text + "\"");
  }
  return numbers;
}

// Duraklar arasında dolaşır, son duraktan başlangıca döner: olduğu yerde hedefe döner, düz gider
class Route
{
public:
  explicit Route(const Settings & settings)
  : settings_(settings)
  {
    require(settings.speed > 0.0, "<speed> sıfırdan büyük olmalı");
    require(settings.turn_speed > 0.0, "<turn_speed> sıfırdan büyük olmalı");
    require(settings.wait >= 0.0, "<wait> eksi olamaz");
    require(settings.stop_distance >= 0.0, "<stop_distance> eksi olamaz");
    require(settings.stop_width > 0.0, "<stop_width> sıfırdan büyük olmalı");
    require(
      std::any_of(
        settings.waypoints.begin(), settings.waypoints.end(),
        [](const Point & point) {return std::hypot(point.x, point.y) > kReached;}),
      "başlangıçtan farklı en az bir <waypoint> gerekir");
  }

  // Öndeki şeritte, durma mesafesinden yakın mı?
  bool blocked_by(const Pose & pose, const Point & other) const
  {
    const double dx = other.x - pose.x;
    const double dy = other.y - pose.y;
    const double ahead = std::cos(pose.yaw) * dx + std::sin(pose.yaw) * dy;
    const double side = -std::sin(pose.yaw) * dx + std::cos(pose.yaw) * dy;
    return ahead > 0.0 && ahead < settings_.stop_distance &&
           std::abs(side) < settings_.stop_width / 2.0;
  }

  // Bir fizik adımında uygulanacak hız; dt saniyedir. İlk çağrıdaki yer başlangıç sayılır
  Velocity step(const Pose & pose, bool blocked, double dt)
  {
    if (targets_.empty()) {
      place_targets(pose);
    }
    if (blocked) {
      return {};
    }
    if (wait_left_ > 0.0) {
      wait_left_ -= dt;
      return {};
    }
    const Point & target = targets_[next_];
    const double dx = target.x - pose.x;
    const double dy = target.y - pose.y;
    const double distance = std::hypot(dx, dy);
    if (distance < kReached) {
      next_ = (next_ + 1) % targets_.size();
      wait_left_ = settings_.wait;
      return {};
    }
    const double error = std::remainder(std::atan2(dy, dx) - pose.yaw, 2.0 * M_PI);
    Velocity velocity;
    velocity.turn = std::clamp(4.0 * error, -settings_.turn_speed, settings_.turn_speed);
    if (std::abs(error) < 0.1) {
      velocity.forward = std::min(settings_.speed, 2.0 * distance);  // durağa yavaşlayarak girer
    }
    return velocity;
  }

private:
  static constexpr double kReached = 0.05;  // m, durağa bu kadar yaklaşınca varmış sayılır

  static void require(bool condition, const char * message)
  {
    if (!condition) {
      throw std::invalid_argument(message);
    }
  }

  void place_targets(const Pose & start)
  {
    const double c = std::cos(start.yaw);
    const double s = std::sin(start.yaw);
    for (const Point & point : settings_.waypoints) {
      targets_.push_back(
        {start.x + c * point.x - s * point.y, start.y + s * point.x + c * point.y});
    }
    targets_.push_back({start.x, start.y});
  }

  Settings settings_;
  std::vector<Point> targets_;  // dünya koordinatında
  std::size_t next_{0};
  double wait_left_{0.0};
};

}  // namespace kasva
