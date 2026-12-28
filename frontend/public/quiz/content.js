/*
 * Nine dilemmas; four defensible choices each.
 * Every trait has 16 achievable points across six answer opportunities.
 * 30 answers award one trait; six also award a smaller secondary trait.
 * Independence and unconventionality are separate archetype signals, not traits.
 */
(function (root) {
  const question = (id, chapter, title, answers) => ({
    id, chapter, title,
    answers: answers.map(([text, points]) => ({ text, points })),
  });

  const questions = [
    question("the-stranger-at-home", "The world according to you", `You're walking towards your house when you see a slim, young brunette girl, around 5'3", with a slightly chubby face, approaching you. She flashes you a friendly smile and says, "Excuse me, but I'm a little lost. Could you help me?"

You ask her what's wrong, and she replies, "My boyfriend's house is over there, but I've lost my keys, and can't get inside."

Taken aback, you realize she's pointing directly at your house. You could swear you caught her winking at you out of the corner of your eye.

What do you do?`, [
      ["You give her an apologetic smile. \"I'm afraid I can't help you with that. You should probably call your boyfriend.\" You decide not to get involved in something you don't understand.", { intelligence: 2, courage: 1 }],
      ["You decide to play along. \"Well, if your boyfriend lives here, I suppose I should introduce myself. What's your name?\"", { charisma: 3 }],
      ["If she really has a boyfriend, you refuse to take advantage of the situation. You offer to call her boyfriend for her.", { moral_integrity: 3 }],
      ["You've missed too many hints in the past to let this slip by. You smile back, saying, \"Who am I to refuse a damsel in distress?\" You open the door for her.", { romantic_attachment: 3 }],
    ]),

    question("the-gates-of-zina", "The world according to you", `Your commanding general has ordered you to capture the enemy city of Zina. However, as you approach its gates, you are surprised to find them standing wide open and completely undefended. You had expected the city to be heavily fortified. Instead, the only person in sight is a lone shepherd, calmly tending to his flock of sheep just outside the city.

He notices your arrival and gives you a hesitant wave. There is unmistakable unease in his expression, though he makes an effort to appear welcoming.

"Good day, traveler! What brings you to Zina? Is there something I can help you with?"

What do you do?`, [
      ["You dismount from your horse and approach the shepherd with an air of friendliness. \"I apologize for the sudden arrival. We're merely passing through, but I wonder if you might spare a moment to tell me about your city.\"", { charisma: 3 }],
      ["You glance toward the empty battlements before addressing your men. \"Our enemy has either abandoned their defenses or is waiting to strike. Either way, we cannot afford to hesitate. Keep your weapons ready, and follow me!\"", { courage: 3 }],
      ["You regard the seemingly deserted walls with suspicion. Though there are no obvious signs of an ambush and Zina appears ripe for the taking, you have no intention of needlessly risking your soldiers' lives and endangering the men who have placed their trust in you.", { kinship_friendship: 3, moral_integrity: 1 }],
      ["You flash a grin at your soldiers. \"It seems our reputation precedes us. Zina has evidently decided that resistance would be beneath their dignity. A sensible choice, if you ask me.\"", { arrogance_pride: 3 }],
    ]),

    question("the-thirteenth-floor", "The world according to you", `Your apartment does not have a 13th floor. In fact, the number 13 is missing from the elevator entirely.

One day, while riding the elevator with your friend, it suddenly jolts to a stop. The doors slowly slide open, revealing a floor neither of you has seen before.

13.

At the far end of the hallway stands a janitor. The moment he sees you, his face turns pale with horror.

"You're not supposed to be here," he whispers urgently. "Come with me. Quickly!"

Before you can respond, your friend grabs your arm and pulls you back.

"Don't listen to him," they say, their voice trembling. "We need to get out of here. Now."

What do you do?`, [
      ["Tell your friend to stay in the elevator while you cautiously approach the janitor. If he turns hostile, you'll have a clear escape route back to the elevator. And if not, well, at least your friend will be out of harm's way.", { courage: 3, kinship_friendship: 1 }],
      ["Leave the elevator and follow the janitor. He looks genuinely terrified, and he might be in danger. Besides, he may be the only person who can explain what's happening.", { moral_integrity: 3 }],
      ["Trust your friend. They've always looked out for you, and you have no reason to doubt them now. You quickly close the elevator doors, keeping a firm hold of their hand.", { romantic_attachment: 3 }],
      ["Ask your friend to close the door while you deliberately trigger the elevator's emergency alarm. You want to see how the building responds.", { intelligence: 3, unconventionality: 2 }],
    ]),

    question("queen-vapuras-arena", "Pride and friendship", `You are a prisoner of the infamous Queen Vapura, whose bloodthirsty reign has turned the suffering of others into public entertainment. Today, you are dragged before a roaring crowd and thrown into the gladiator pit. Thousands of spectators scream and bay for blood, their voices echoing through the arena.

Across the bloodstained sand stands your opponent: a young man, scarcely older than yourself. With a gasp of horror, you realize that something is terribly wrong with him. His clothes are in tatters, his body bears countless scars, and his vacant eyes betray a mind seemingly lost to madness. He snarls and claws at the ground like an animal. What sort of horrors must the Queen have inflicted upon this poor soul to reduce him to such a state?

A horn sounds and the iron gates begin to open.

What do you do?`, [
      ["You manage to pin the man down using your superior strength, but refuse to deliver the killing blow. Instead, you turn toward the crowd and cry out, \"Is this what passes for entertainment? Have we truly fallen so low that we would cheer for the slaughter of a broken man?\"", { moral_integrity: 3, unconventionality: 2 }],
      ["Though you feel great sorrow at the thought of killing this poor wretch, your remind yourself that you have friends and loved ones home waiting for you back home. Besides, perhaps putting him out of his misery is the kindest thing you can do.", { kinship_friendship: 3, romantic_attachment: 1 }],
      ["You turn toward the royal balcony and address the Queen herself. \"Is this truly the best you can offer me, Your Majesty? I refuse to fight such a weak and pathetic opponent. Send me a worthy challenger!\"", { arrogance_pride: 3 }],
      ["You decide that survival depends on winning over the Queen and her spectators. Rather than resist the fight, you embrace it, pulling on a thrilling display of violence to earn their cheers. After all, a crowd that loves you might just demand that you be allowed to live.", { charisma: 3 }],
    ]),

    question("the-birthday-offer", "Pride and friendship", `It's your fifteenth birthday. You and your older brother have been orphans for as long as you can remember, raised by an aunt and uncle who have always treated you as their own children.

This year, they have a rather special present for you: They want to adopt you both.

"We love you dearly," your aunt says with a warm smile. "We'd like nothing more than to make you our children officially. What do you say?"

You're overjoyed by the prospect and are just about to accept when, to your surprise, your older brother shakes his head.

"I'm sorry," he says firmly. "I don't think I can agree to this."

Your aunt and uncle look bewildered, and all eyes turn toward you.

What do you do?`, [
      ["You accept. Your aunt and uncle are family, after all, and they've cared for you as their own children all these years. You decide to persuade your brother later.", { kinship_friendship: 3 }],
      ["You accept. At long last, you'll have a proper family and a home to call your own. And perhaps, with good social standing, you'll be able to marry a beautiful girl and settle down.", { romantic_attachment: 3 }],
      ["You decline. You appreciate everything your aunt and uncle have done, but you refuse to let gratitude dictate your future. Their generosity does not obligate you to accept, and your choices are yours alone.", { intelligence: 3 }],
      ["You decline. Accepting would mean taking on familial obligations and responsibilities for the foreseeable future. You're not ready to be tied down; there's a whole world out there waiting to be explored, and you intend to face it on your own terms.", { courage: 3, independence: 2, arrogance_pride: 1 }],
    ]),

    question("claras-warning", "Pride and friendship", `Your friend has been pestering you to visit a psychic named Clara, who supposedly possesses divine powers. Curious, you finally decide to pay her a visit.

After examining your palm and laying out her tarot cards, Clara grows serious.

"You have accumulated tremendous bad karma from a previous life," she warns. "Unless you cleanse it, misfortune will find its way to your doorstep."

She offers a special cleansing ritual for $5,000, but you suspect it's a scam and decline.

Over the next few days, Clara sends several messages urging you to reconsider, but eventually goes silent.

A week later, you suddenly jolt awake in the dead of night. A masked stranger is standing over your bed, staring directly into your eyes. You want to scream, but your body refuses to move. The moment he realizes you're awake, he scrambles out through your bedroom window and vanishes into the darkness.

Shaken, you call the police. The intruder is long gone, and several valuables are missing.

Just as the officers are leaving, your phone buzzes. It's Clara:

*"I've been thinking about you lately. Sometimes, things happen for a reason, even if we don't understand them right away. Let me know if you've had a change of heart."*

Your blood runs cold. How could she possibly know? Was this really a coincidence, or is something far more sinister at play?

What do you do?`, [
      ["You immediately share Clara's messages with the police. You have no concrete evidence against her, but the timing is certainly suspicious, and the information might prove useful. You also make sure to tell your friend what happened. She was the one who introduced you to Clara, and she deserve to know what Clara's up to. Withholding this information would be irresponsible.", { moral_integrity: 3 }],
      ["You scoff at Clara's message. You aren't about to start believing in curses and supernatural nonsense just because you've had a run of bad luck. You ignore her message and decide against telling your friend about the supposed connection. You know she trusts Clara completely, so telling her might make matters worse. You will handle this with the police.", { arrogance_pride: 3, independence: 2 }],
      ["You aren't sure if Clara is friend or foe, but you know where you can find safety and comfort. You immediately think of your partner and decide to stay with them for a while. You confide in them and seek their advice before making any further decisions.", { romantic_attachment: 3 }],
      ["You decide that playing along is your best chance of getting answers. You reply to Clara, pretending to be frightened and reconsidering her offer. You even tell your friend about what happened, carefully letting your desperation show. If Clara is hiding something, perhaps a little convincing acting will get her to reveal more than she intends.", { charisma: 3 }],
    ]),

    question("the-jellyfish-spacecraft", "The great decision", `A strange, jellyfish-shaped spacecraft descends from the sky, gliding silently over the rooftops before settling in the middle of your neighborhood.

Its arrival sends residents pouring into the streets, where hundreds of tiny, black, tentacled creatures begin spilling from its underside. Each is barely the length of a finger, yet they move with an eerie sense of purpose.

As curious onlookers gather and phones rise to capture the spectacle, the creatures suddenly swarm a nearby woman, enveloping her in a writhing mass of dark tendrils.

To everyone's astonishment, the mass lifts her effortlessly off the ground and begins carrying her back toward the spacecraft.

The woman remains motionless, her body swaying gently with the creatures' movements.

Panic spreads through the crowd. Some scream for help, others continue filming, but nobody dares approach.

Moments later, the woman vanishes inside the spacecraft, leaving the crowd staring in disbelief.

What do you do?`, [
      ["Someone was just carried off by aliens, and everyone is standing around recording the spectacle on their phones? You step forward and begin directing the crowd, ordering people to stand back and stop panicking. Clearly, someone needs to take charge, and nobody else seems capable of making rational decisions.", { arrogance_pride: 3 }],
      ["Rather than focusing entirely on the aliens, you pay close attention to how the creatures behave around the spectators. You begin studying their movements and reactions, wondering whether their responses to human fear, movement, and curiosity might reveal something about their intentions.", { intelligence: 3, unconventionality: 2 }],
      ["You notice several spectators standing dangerously close to the spacecraft. Recognizing that the situation could quickly turn disastrous, you step forward and convince them to retreat. You help clear the surrounding streets, ensuring that emergency responders can reach the scene safely. There's no point creating more victims.", { courage: 3, charisma: 1 }],
      ["The bizarre encounter makes you think about your own family and friends. You immediately reach for your phone, checking that your loved ones are safe and warning them to stay indoors. Whatever is happening, you don't intend to let those closest to you get caught up in it.", { kinship_friendship: 3 }],
    ]),

    question("the-price-of-returning", "The Price of Resurrection", `There is someone you have never been able to forget. Someone whose death left a void in your life that nothing has ever managed to fill. For years, you have searched for a way to bring them back, delving into forbidden texts and ancient occult practices.

Your search eventually leads you to Draul, Prince of the Underworld, the only being said to possess dominion over the souls of the departed.

Tonight, you have finally gathered everything necessary to summon him. You sprinkle your blood around you in the shape of an octagon and begin chanting the incantation.

But something unexpected happens.

An ethereal maiden materializes before you. Her delicate human torso gives way to a long, sinuous serpent's tail, its iridescent emerald scales shimmering in the dim light. She glides effortlessly around you, studying you with mesmerizing eyes.

"How touching. A little mortal who cannot let go."

Her fingers trace your jaw, and she smiles, revealing two delicate fangs.

"Tell me, little one... do you truly understand what it means to bring back the dead?"

She warns you that resurrection is possible, but those who return from the Underworld rarely do so unchanged. Before you can ask what she means, she withdraws with a mischievous smile.

"Draul may grant your wish, but I wonder whether you'll still want it once you understand the price."

She begins to dematerialize.

What do you do?`, [
      ["You decide to proceed with the ritual, but you have no intention of placing yourself at Draul's mercy. You have studied the occult for years, and you know better than to trust supernatural beings. If necessary, you will find a way to bind the Prince of the Underworld and compel him to fulfill your wishes. As for the maiden, you have no particular interest in her warnings. She has her own motives, just as everyone else does.", { intelligence: 2, independence: 2 }],
      ["You decide to strike a bargain with the maiden. If she knows something about the consequences of resurrection, then surely that knowledge is worth negotiating for. You propose an exchange: in return for revealing everything she knows about Draul and the ritual, you will grant her a favor of her choosing. Of course, such a bargain is binding under the laws of the spirit world, and breaking your promise would cost you dearly.", { charisma: 3 }],
      ["You decide to abandon the ritual. Perhaps grief has clouded your judgment, making you willing to tamper with forces you barely understand. The dead have their place, and perhaps they should be allowed to rest. No matter how dearly you miss them, you cannot justify risking another life for the sake of your own longing.", { moral_integrity: 3 }],
      ["You find yourself reluctant to let the maiden disappear. There is something strangely captivating about her, and you cannot help wondering why she has taken such an interest in your affairs. Perhaps she knows more than she is willing to admit. You decide to abandon the ritual for now and attempt to summon her again. After all, you would rather get to know her before making any life-altering decisions.", { romantic_attachment: 3 }],
    ]),

    question("second-water", "The great decision", `For several nights, you have been plagued by disturbing nightmares. In them, familiar faces belong to grotesque creatures, their human appearances little more than masks concealing something monstrous.

You dismiss them as mere dreams—until one morning, you wake to find that they have become reality.

The pedestrians on your way to work bear twisted faces and unnatural limbs. Your breakfast resembles a heap of bloody flesh, yet nobody seems to notice. Even your closest friends have changed, though they speak and laugh as they always have.

Terrified, you flee into an empty street. A black hearse pulls up beside you, and its driver rolls down the window.

"You're not like the others, are you?"

He looks unmistakably human.

"You're one of the few still left. If you wish to survive, come with me. There's a sanctuary called Second Water. We're gathering all the survivors."

He opens the passenger door.

What do you ask him?`, [
      ["\"How do you know I'm one of the few? Have you met anyone else like me?\" You straighten your posture. If there really are so few humans left, you want to know just how rare you are. Perhaps your survival means something more than mere chance.", { arrogance_pride: 3 }],
      ["\"Have you considered that we're the ones who are different?\" You ask whether the driver has ever considered that the creatures might perceive themselves as perfectly normal. Perhaps humanity hasn't been replaced at all. Perhaps something has happened to your perception of reality.", { intelligence: 3, unconventionality: 2 }],
      ["\"Could you tell me where Second Water is? I'd rather make my own way there.\" You're not entirely convinced you can trust this stranger. Perhaps travelling alone would be safer than accepting a ride from someone whose intentions you know nothing about. Besides, there's something rather unsettling about being offered a lift in a hearse.", { courage: 3, independence: 2 }],
      ["\"How many people have you managed to save?\" You ask the driver about the other survivors. You wonder whether they have found comfort in one another or whether fear and desperation have driven them apart. If you're going to Second Water, you want to know what kind of community awaits you.", { kinship_friendship: 3 }],
    ]),
  ];

  if (typeof module !== "undefined" && module.exports) module.exports = questions;
  else root.AxiomQuizQuestions = questions;
})(typeof globalThis !== "undefined" ? globalThis : this);
