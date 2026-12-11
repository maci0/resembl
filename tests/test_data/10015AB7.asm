; ---- 10015AB7 ----
?_2396:
    mov ecx, dword [?_5668]
    push esi
    push 88
    push 589
    push ecx
    call ?_3143
    push esi
    call ?_3029
    push ?_5406
    push 47580
    call ?_0640
    add esp, 28
    mov dword [?_5693], eax
    test eax, eax
    jnz ?_2397
    pop edi
    pop esi
    mov eax, 4294967292
    pop ebx
    add esp, 520
    ret
