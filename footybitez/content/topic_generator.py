import random
import os
import json

class TopicPoolExhausted(ValueError):
    """No configured topic remains after shared publication-history filtering."""


class TopicGenerator:
    def __init__(self):
        self.used_topics_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "used_topics.json")
        os.makedirs(os.path.dirname(self.used_topics_file), exist_ok=True)
        
        # Define categories and their specific topics
        self.categories = {
            "Football Stories": [
                "The rise and fall of Ronaldinho",
                "How Leicester City won the impossible title",
                "The tragic career of Adriano",
                "The day football changed forever",
                "Jamie Vardy's rise from non-league",
                "The miracle of Istanbul 2005",
                "Zlatan Ibrahimovic's journey",
                "Didier Drogba stopping a civil war"
            ],
            "Mysteries & Dark Side": [
                "The strangest match ever played",
                "Footballers who disappeared",
                "The biggest scandals in football history",
                "Matches that were fixed",
                "The curse of Bela Guttmann",
                "Ronaldo's 1998 World Cup final mystery",
                "The darker side of the Qatar World Cup"
            ],
            "Comparisons & Debates": [
                "Lionel Messi vs Cristiano Ronaldo: who really won more?",
                "Prime Neymar vs Prime Ronaldinho",
                "Best World Cup team ever?",
                "Real Madrid vs Barcelona: The ultimate rivalry",
                "Premier League vs La Liga: Which is better?",
                "Erling Haaland vs Kylian Mbappe: The new era",
                "Manchester City vs Arsenal: The modern tactical battle",
                "Lionel Messi in MLS vs Cristiano Ronaldo in Saudi Pro League"
            ],
            "What If?": [
                "What if Neymar never left Barcelona?",
                "What if Lionel Messi joined Chelsea?",
                "What if VAR existed in 1990?",
                "What if Brazil didn’t lose 7–1 to Germany?",
                "What if Cristiano Ronaldo stayed at Manchester United in 2009?",
                "What if Robert Lewandowski joined Blackburn Rovers?"
            ],
            "Tactics & IQ": [
                "Why Pep Guardiola changed football",
                "How tiki-taka really works",
                "Why parking the bus works",
                "The most dangerous counterattack ever",
                "The role of the False 9 explained",
                "Gegenpressing explained simply"
            ],
            "World Cup & Stats": [
                "History of the FIFA World Cup",
                "Total cost of hosting the World Cup by country",
                "Top 5 highest attendance in football history",
                "Why FIFA expanded the World Cup to 48 teams",
                "Where the World Cup is headed next: 2030 and 2034",
                "The most expensive World Cup ever (Qatar)",
                "Evolution of the World Cup Trophy"
            ],
            "Shocking Moments": [
            	"The goal that shocked the world",
                "The worst miss in football history",
                "The most disrespectful celebration ever",
                "When a goalkeeper scored from 100 meters",
                "Zidane's headbutt in 2006",
                "Suarez's bite at the 2014 World Cup"
            ],
            "Money & Transfers": [
                "The most expensive mistake in football",
                "Transfers that destroyed careers",
                "Why PSG failed despite billions",
                "How agents control football",
                "The Neymar transfer that broke the market",
                "Chelsea's billion pound squad"
            ],
            "Referees, Rules & Weird Laws": [
                "Goals that shouldn’t have counted",
                "Strangest red cards ever",
                "Rules you didn’t know exist",
                "When referees decided championships",
                "The story of the first ever red card",
                "Why goalkeepers can't pick up backpasses"
            ],
            "Rankings & Lists": [
                "Top 10 one-season wonders in Premier League history",
                "Top 5 greatest Champions League comebacks",
                "Top 7 fastest goals in football history",
                "Top 10 most aggressive players in La Liga and Premier League",
                "Top 5 goalkeepers of the modern era",
                "The most decorated football players in history"
            ],
            "Psychology & Mental Side": [
                "Why players choke in finals",
                "How pressure destroys talent",
                "Why penalties are psychological",
                "Why home fans matter",
                "The psychology of a captain",
                "How confidence affects goalscoring"
            ],
            "Football Explained Simply": [
                "Why offsides exist",
                "Why goalkeepers wear gloves",
                "Why kits change every season",
                "Why football has 11 players",
                "How transfer fees work",
                "How the offside rule has changed"
            ],
            "Rivalries & Wars": [
                "El Clasico: more than football",
                "Why Boca vs River is dangerous",
                "The deadliest rivalry match",
                "Derbies that started riots",
                "Celtic vs Rangers: The Old Firm",
                "Manchester United vs Liverpool hate"
            ]
        }
        
        # Distinct, evergreen stories with concrete entities for grounded research.
        # Publication history, not this list, remains the source of truth for duplicates.
        self.categories.update({
            "Historic club seasons": [
                "Nottingham Forest's 1979 European Cup triumph",
                "Nottingham Forest's 1978 English league title under Brian Clough",
                "Aberdeen's 1983 European Cup Winners Cup campaign",
                "Ajax's 1995 Champions League final against AC Milan",
                "Porto's 2004 Champions League final against Monaco",
                "Sampdoria's 1991 Serie A title season",
                "Deportivo La Coruna's 2000 Spanish league title",
                "Kaiserslautern's 1998 Bundesliga title after promotion",
                "Montpellier's 2012 Ligue 1 title season",
                "Wolfsburg's 2009 Bundesliga title season",
                "Lille's 2011 domestic double",
                "Napoli's 1987 first Serie A title",
                "Bayer Leverkusen's unbeaten 2024 Bundesliga campaign",
                "Inter Milan's 2010 Serie A Coppa Italia Champions League treble",
                "Feyenoord's 1970 European Cup final",
                "Celtic's 1967 Lisbon Lions European Cup triumph",
                "Red Star Belgrade's 1991 European Cup final",
                "Steaua Bucharest's 1986 European Cup final penalty shootout",
                "Marseille's 1993 Champions League final",
                "PSV Eindhoven's 1988 European Cup campaign",
                "Atalanta's 2024 Europa League final against Bayer Leverkusen",
                "Villarreal's 2021 Europa League final penalty shootout",
                "Sevilla's first UEFA Cup final in 2006",
                "Bologna's 2024 Champions League qualification under Thiago Motta",
            ],
            "International football turning points": [
                "Denmark's unexpected Euro 1992 championship",
                "Greece's Euro 2004 run under Otto Rehhagel",
                "Senegal's 2002 World Cup opening match against France",
                "Cameroon's 1990 World Cup quarterfinal run",
                "South Korea's 2002 World Cup semifinal run",
                "Morocco's 2022 World Cup quarterfinal against Portugal",
                "Iceland's Euro 2016 knockout win against England",
                "Wales at Euro 2016 under Chris Coleman",
                "Costa Rica's 2014 World Cup group stage campaign",
                "Croatia's 1998 World Cup third place finish",
                "Uruguay's 2011 Copa America title",
                "Chile's 2015 Copa America final against Argentina",
                "Zambia's 2012 Africa Cup of Nations final",
                "Ivory Coast's 2015 Africa Cup of Nations penalty shootout",
                "Australia's 2006 World Cup knockout qualification",
                "Japan's 2022 World Cup group stage win against Spain",
                "Saudi Arabia's 2022 World Cup win against Argentina",
                "The Netherlands' Euro 1988 final against the Soviet Union",
                "France's first European Championship title in 1984",
                "Germany's Euro 1996 golden goal final",
                "Norway's 1995 Women's World Cup victory",
                "Japan's 2011 Women's World Cup final",
                "England's Euro 2022 women's football final against Germany",
                "Spain's 2023 Women's World Cup title campaign",
            ],
            "People and places": [
                "Lev Yashin's Ballon d'Or achievement in 1963",
                "George Weah's 1995 Ballon d'Or achievement",
                "Hristo Stoichkov's role in Bulgaria's 1994 World Cup campaign",
                "Roger Milla's return at the 1990 World Cup",
                "Marta and the 2007 Women's World Cup Golden Boot",
                "Miroslav Klose's World Cup goal record journey",
                "Davor Suker's 1998 World Cup Golden Boot",
                "Gianluigi Buffon's 2006 World Cup campaign with Italy",
                "Ferenc Puskas at Real Madrid after leaving Hungary",
                "Garrincha's role in Brazil's 1962 World Cup win",
                "Pavel Nedved's 2003 Ballon d'Or season",
                "Kaka's 2007 Champions League season with AC Milan",
                "Andriy Shevchenko's 2004 Ballon d'Or season",
                "Luka Modric's 2018 Ballon d'Or season",
                "George Best's 1968 European Cup final",
                "Lilian Thuram's two goals in the 1998 World Cup semifinal",
                "The history of the Maracana stadium",
                "How the San Siro stadium became home to two clubs",
                "The construction of the new Wembley Stadium",
                "Dortmund's Yellow Wall and the Westfalenstadion",
                "The origins of the Celtic Park stadium",
                "Why Athletic Bilbao recruits players from the Basque region",
                "The origins of the Copa Libertadores trophy",
                "The history of football's Panenka penalty",
            ],
            "The game behind the game": [
                "The history of the penalty shootout in professional football",
                "How the Bosman ruling changed European football contracts",
                "How goal-line technology works in football",
                "How the UEFA Champions League coefficient system works",
                "Why football introduced the yellow and red card system",
                "How the golden goal rule worked and why it ended",
                "Why the away goals rule was removed from UEFA competitions",
                "How the FIFA Club World Cup changed its tournament format",
                "The purpose of solidarity payments in football transfers",
                "What training compensation means in FIFA football transfers",
                "How professional football loans work",
                "What a release clause means in a football contract",
                "How a football player can become a free agent",
                "How promotion and relegation work in the English Football League",
                "Why football clubs maintain youth academies",
                "How the European Championship qualification playoffs work",
                "What expected goals measures in football analytics",
                "How football analysts estimate pressing intensity with PPDA",
                "Why pressing traps can isolate a defender",
                "How overlapping and underlapping fullbacks create passing options",
                "The difference between man marking and zonal marking at corners",
                "How a double pivot works in a 4-2-3-1 football formation",
                "Why a rest defence matters during an attacking transition",
                "How the five substitution rule entered competitive football",
            ],
        })

        # Flatten for legacy support or random "any" selection
        self.all_topics = []
        for cat_topics in self.categories.values():
            self.all_topics.extend(cat_topics)

    def _load_used_topics(self):
        """Loads the set of used topics from JSON."""
        if not os.path.exists(self.used_topics_file):
            return set()
        try:
            with open(self.used_topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return set(t.lower() for t in data)
        except Exception as e:
            print(f"Warning: Failed to load used topics: {e}")
            return set()

    def mark_topic_as_used(self, topic):
        """Adds a topic to the used list and persists it."""
        try:
            used = self._load_used_topics()
            used.add(topic.lower())
            
            with open(self.used_topics_file, 'w', encoding='utf-8') as f:
                json.dump(list(used), f, indent=2)
        except Exception as e:
            print(f"Error saving used topic: {e}")

    def get_random_topic(self, category=None, excluded_topics=None):
        """
        Selects a random topic.
        If category is provided, selects from that category.
        Otherwise, selects a random category first.
        """
        used_topics = self._load_used_topics() | {value.lower() for value in (excluded_topics or [])}
        from footybitez.content.history import ContentHistory
        history = ContentHistory()
        def is_unused(topic):
            return topic.lower() not in used_topics and not history.is_duplicate(topic)

        # Prefer a source-ready editorial backlog over speculative random
        # topics. Each pack is verified again by the daily source preflight.
        if not category:
            from footybitez.content.reviewed_sources import available_topics as reviewed_topics
            reviewed=reviewed_topics()
            ready=[(topic,name) for name,topics in self.categories.items()
                   for topic in topics if topic in reviewed and is_unused(topic)]
            if ready:
                return random.choice(ready)

        # Select Category
        if not category:
            category = random.choice(list(self.categories.keys()))
            
        print(f"Selected Category: {category}")
        
        possible_topics = self.categories.get(category, self.all_topics)
        
        # Filter available topics
        available_topics = [topic for topic in possible_topics if is_unused(topic)]
        
        if not available_topics:
            unused = [(topic, name) for name, topics in self.categories.items()
                      for topic in topics if is_unused(topic)]
            if not unused:
                raise TopicPoolExhausted("All configured topics have been used. Add fresh topics before publishing again.")
            return random.choice(unused)
            
        return random.choice(available_topics), category

if __name__ == "__main__":
    generator = TopicGenerator()
    topic, cat = generator.get_random_topic()
    print(f"Category: {cat}\nTopic: {topic}")
