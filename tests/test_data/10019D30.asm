; ---- 10019D30 ----
?_2983:
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+14H]
    push edi
    call ?_2963
    add esp, 4
    test eax, eax
    jnz ?_2984
    push 1
    push ?_5440
    push 12766
    push ?_5397
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
