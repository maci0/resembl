; ---- 10005CBD ----
?_0568:
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    ret
    nop
?_0569:
    dd ?_0541
    dd ?_0544
    dd ?_0555
    dd ?_0558
    dd ?_0560
    dd ?_0562
    dd ?_0564
    dd ?_0546
    dd ?_0550
    dd ?_0551
    dd ?_0552
    dd ?_0553
    dd ?_0567
    dd ?_0568
?_0570: push ecx
    push ebx
    push edi
    mov edi, dword [esp+20H]
    push 4
    push 19
    mov dword [esp+10H], 0
    mov eax, dword [edi+28H]
    push eax
    call near [edi+20H]
    mov ebx, eax
    add esp, 12
    test ebx, ebx
    jnz ?_0571
    pop edi
    mov eax, 4294967292
    pop ebx
    pop ecx
    ret
