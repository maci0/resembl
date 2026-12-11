; ---- 10013259 ----
?_2154:
    push edi
    push 1
    lea ecx, [esp+28H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2155
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
