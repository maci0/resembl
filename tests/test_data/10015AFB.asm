; ---- 10015AFB ----
?_2397:
    push ?_5405
    push 1372696
    call ?_0640
    mov edi, eax
    add esp, 8
    test edi, edi
    mov dword [?_5669], edi
    jnz ?_2398
    pop edi
    pop esi
    mov eax, 4294967291
    pop ebx
    add esp, 520
    ret
