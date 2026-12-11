; ---- 10016F80 ----
?_2587:
    mov eax, dword [?_5690]
    push esi
    xor cl, cl
    lea esi, [eax+0A900H]
    mov eax, dword [?_5668]
    test eax, eax
    jnz ?_2588
    xor eax, eax
    pop esi
    ret
