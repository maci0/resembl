; ---- 10015F70 ----
?_2440:
    sub esp, 40
    push esi
    push 10
    push 5
    push 1
    mov dword [esp+18H], 146
    mov dword [esp+1CH], 147
    mov dword [esp+20H], 148
    mov dword [esp+24H], 149
    mov dword [esp+28H], 150
    mov dword [esp+2CH], 151
    mov dword [esp+30H], 731
    mov dword [esp+34H], 0
    call ?_2609
    add esp, 12
    mov dword [?_5533], eax
    test eax, eax
    jnz ?_2441
    push 1
    push ?_5416
    push 1999
    push ?_5397
    call ?_0267
    add esp, 16
    pop esi
    add esp, 40
    ret
