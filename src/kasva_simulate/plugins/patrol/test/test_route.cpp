#include <gtest/gtest.h>

#include "route.hpp"

using kasva::Pose;
using kasva::Route;
using kasva::Settings;

namespace
{

constexpr double kDt = 0.01;

Settings settings_with(std::vector<kasva::Point> waypoints)
{
  Settings settings;
  settings.waypoints = std::move(waypoints);
  return settings;
}

// Aracı seconds saniye yürütür, vardığı yeri döndürür
Pose drive(Route & route, Pose pose, double seconds)
{
  for (double time = 0.0; time < seconds; time += kDt) {
    const auto velocity = route.step(pose, false, kDt);
    pose.yaw += velocity.turn * kDt;
    pose.x += velocity.forward * std::cos(pose.yaw) * kDt;
    pose.y += velocity.forward * std::sin(pose.yaw) * kDt;
  }
  return pose;
}

}  // namespace

TEST(ParseNumbers, ReadsExactCount)
{
  EXPECT_EQ(kasva::parse_numbers("waypoint", " 5 -1.5 ", 2), (std::vector<double>{5.0, -1.5}));
  for (const char * text : {"", "5", "5 1 2", "5 x", "5,1", "5 1m"}) {
    EXPECT_THROW(kasva::parse_numbers("waypoint", text, 2), std::invalid_argument) << text;
  }
}

TEST(Route, RejectsInvalidSettings)
{
  const auto rejected = [](auto change) {
      auto settings = settings_with({{2.0, 0.0}});
      change(settings);
      EXPECT_THROW(Route{settings}, std::invalid_argument);
    };
  rejected([](Settings & s) {s.waypoints.clear();});
  rejected([](Settings & s) {s.waypoints = {{0.0, 0.0}};});
  rejected([](Settings & s) {s.speed = 0.0;});
  rejected([](Settings & s) {s.turn_speed = -1.0;});
  rejected([](Settings & s) {s.wait = -1.0;});
  rejected([](Settings & s) {s.stop_distance = -1.0;});
  rejected([](Settings & s) {s.stop_width = 0.0;});
}

TEST(Route, GoesToWaypointAndReturns)
{
  auto settings = settings_with({{2.0, 0.0}});
  settings.wait = 3.0;
  // Duraklar başlangıç yönüne göredir: +y'ye bakan araç +y'ye gider
  const Pose start{1.0, 1.0, M_PI_2};
  Route route(settings);

  Pose pose = drive(route, start, 6.5);  // 2 m / 0.5 m/s, sonunda yavaşlar ve bekler
  EXPECT_NEAR(pose.x, 1.0, 0.06);
  EXPECT_NEAR(pose.y, 3.0, 0.06);
  pose = drive(route, pose, 11.5);       // kalan bekleme, 180 derece dönüş, geri geliş
  EXPECT_NEAR(pose.x, 1.0, 0.06);
  EXPECT_NEAR(pose.y, 1.0, 0.06);
}

TEST(Route, TurnsInPlaceBeforeDriving)
{
  Route route(settings_with({{0.0, 2.0}}));
  const auto velocity = route.step(Pose{}, false, kDt);
  EXPECT_DOUBLE_EQ(velocity.forward, 0.0);
  EXPECT_GT(velocity.turn, 0.0);
}

TEST(Route, StopsWhileBlocked)
{
  Route route(settings_with({{5.0, 0.0}}));
  EXPECT_DOUBLE_EQ(route.step(Pose{}, true, kDt).forward, 0.0);
  EXPECT_GT(route.step(Pose{}, false, kDt).forward, 0.0);
}

TEST(Route, OnlyModelsAheadBlock)
{
  auto settings = settings_with({{5.0, 0.0}});
  settings.stop_distance = 2.0;
  settings.stop_width = 1.0;
  const Route route(settings);
  const Pose facing_left{1.0, 1.0, M_PI_2};
  EXPECT_TRUE(route.blocked_by(facing_left, {1.0, 2.5}));
  EXPECT_FALSE(route.blocked_by(facing_left, {1.0, 3.5}));   // uzak
  EXPECT_FALSE(route.blocked_by(facing_left, {1.8, 2.0}));   // yanda
  EXPECT_FALSE(route.blocked_by(facing_left, {1.0, 0.5}));   // arkada
}
