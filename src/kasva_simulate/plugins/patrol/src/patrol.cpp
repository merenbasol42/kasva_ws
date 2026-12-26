// Eklendiği modeli duraklar arasında dolaştırır; önüne hareketli bir model (robot, raf) çıkınca
// durur, çekilince sürer. Parametreler route.hpp içindeki Settings'tir, SDF'te aynı adla yazılır.
// Kullanım örneği: models/tow_tractor/model.sdf

#include <chrono>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>

#include <gz/common/Console.hh>
#include <gz/math/Pose3.hh>
#include <gz/plugin/Register.hh>
#include <gz/sim/Model.hh>
#include <gz/sim/System.hh>
#include <gz/sim/Util.hh>
#include <gz/sim/components/AngularVelocityCmd.hh>
#include <gz/sim/components/LinearVelocityCmd.hh>
#include <gz/sim/components/Model.hh>
#include <gz/sim/components/ParentEntity.hh>
#include <gz/sim/components/Static.hh>

#include "route.hpp"

namespace kasva
{

namespace
{

Settings read_settings(const sdf::Element & sdf)
{
  Settings settings;
  for (auto element = sdf.GetFirstElement(); element; element = element->GetNextElement()) {
    const std::string name = element->GetName();
    const std::string text = element->Get<std::string>();
    const auto number = [&] {return parse_numbers(name, text, 1)[0];};
    if (name == "waypoint") {
      const auto xy = parse_numbers(name, text, 2);
      settings.waypoints.push_back({xy[0], xy[1]});
    } else if (name == "speed") {
      settings.speed = number();
    } else if (name == "turn_speed") {
      settings.turn_speed = number();
    } else if (name == "wait") {
      settings.wait = number();
    } else if (name == "stop_distance") {
      settings.stop_distance = number();
    } else if (name == "stop_width") {
      settings.stop_width = number();
    } else {
      throw std::invalid_argument("bilinmeyen parametre <" + name + ">");
    }
  }
  return settings;
}

Pose planar(const gz::math::Pose3d & pose)
{
  return {pose.X(), pose.Y(), pose.Yaw()};
}

}  // namespace

class Patrol : public gz::sim::System, public gz::sim::ISystemConfigure,
  public gz::sim::ISystemPreUpdate
{
public:
  void Configure(
    const gz::sim::Entity & entity, const std::shared_ptr<const sdf::Element> & sdf,
    gz::sim::EntityComponentManager & ecm, gz::sim::EventManager &) override
  {
    const gz::sim::Model model(entity);
    try {
      if (!model.Valid(ecm) || model.Static(ecm)) {
        throw std::invalid_argument("eklenti <static> olmayan bir <model> içine yazılmalı");
      }
      // Modelin yeri burada okunmaz: çalışan dünyaya sonradan eklenen modele yeri henüz verilmemiştir
      route_.emplace(read_settings(*sdf));
      model_ = entity;
    } catch (const std::invalid_argument & error) {
      gzerr << "[kasva::Patrol] " << (model.Valid(ecm) ? model.Name(ecm) : "?")
            << " hareket etmeyecek: " << error.what() << std::endl;
    }
  }

  void PreUpdate(
    const gz::sim::UpdateInfo & info, gz::sim::EntityComponentManager & ecm) override
  {
    if (!route_ || info.paused) {
      return;
    }
    const auto pose = gz::sim::worldPose(model_, ecm);
    if (!height_) {
      height_ = pose.Z();
    }
    const auto velocity = route_->step(
      planar(pose), blocked(planar(pose), ecm), std::chrono::duration<double>(info.dt).count());

    // İkisi de aracın kendi eksenindedir. Fizik her adımda sıfırlar, o yüzden hep yazılır.
    // Yükseklik ve eğim düzeltilir, yoksa çarpan bir robot aracı kalıcı olarak yamultur
    ecm.SetComponentData<gz::sim::components::LinearVelocityCmd>(
      model_, {velocity.forward, 0.0, 2.0 * (*height_ - pose.Z())});
    ecm.SetComponentData<gz::sim::components::AngularVelocityCmd>(
      model_, {-2.0 * pose.Roll(), -2.0 * pose.Pitch(), velocity.turn});
  }

private:
  bool blocked(const Pose & pose, const gz::sim::EntityComponentManager & ecm) const
  {
    const auto world = ecm.ParentEntity(model_);
    bool found = false;
    ecm.Each<gz::sim::components::Model, gz::sim::components::Static,
      gz::sim::components::ParentEntity>(
      [&](const gz::sim::Entity & other, const gz::sim::components::Model *,
      const gz::sim::components::Static * is_static,
      const gz::sim::components::ParentEntity * parent) {
        if (other != model_ && !is_static->Data() && parent->Data() == world) {
          const auto place = gz::sim::worldPose(other, ecm);
          found = route_->blocked_by(pose, {place.X(), place.Y()});
        }
        return !found;  // false: aramayı bitir
      });
    return found;
  }

  gz::sim::Entity model_{gz::sim::kNullEntity};
  std::optional<Route> route_;     // boşsa parametreler geçersizdir, model durur
  std::optional<double> height_;   // m, başlangıçtaki
};

}  // namespace kasva

GZ_ADD_PLUGIN(
  kasva::Patrol, gz::sim::System,
  kasva::Patrol::ISystemConfigure, kasva::Patrol::ISystemPreUpdate)
