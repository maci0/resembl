; ---- 1001329F ----
?_2156:
    push edi
    push 1
    push 4
    push ?_5549
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2158
?_2157: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 12
    ret
