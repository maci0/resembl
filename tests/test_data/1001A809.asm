; ---- 1001A809 ----
?_3110:
    cmp dword [esp+4H], -32
    ja ?_3112
?_3111: push dword [esp+4H]
    call ?_3114
    test eax, eax
    pop ecx
    jnz ?_3113
    cmp dword [esp+8H], eax
    jz ?_3113
    push dword [esp+4H]
    call ?_3635
    test eax, eax
    pop ecx
    jnz ?_3111
?_3112: xor eax, eax
?_3113: ret
