import { accessOptions } from './access-options'
export function AccessCards() {
  return <div className="public-card-grid access-grid">{accessOptions.map(option=><article className="panel access-card" key={option.name}>
    <p className="public-kicker">{option.type}</p><h3>{option.name}</h3><p>{option.description}</p>
    <ul className="public-features">{option.features.map(feature=><li key={feature}>{feature}</li>)}</ul>
  </article>)}</div>
}

